"""Shared pieces of the evaluation harness: paths, gold-file loaders and checks, label mapping,
run folders and the environment record.

Paths can be redirected for tests with EVAL_GOLD_DIR and EVAL_RUNS_DIR (never put test data in
eval/gold). Nothing here invents values: a blank gold cell stays blank, and a row that does not
validate is reported and left out, never repaired.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Any

EVAL_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EVAL_DIR.parent
GOLD_DIR = Path(os.environ.get("EVAL_GOLD_DIR", EVAL_DIR / "gold"))
RUNS_DIR = Path(os.environ.get("EVAL_RUNS_DIR", EVAL_DIR / "runs"))
RESULTS_TEMPLATE = BACKEND_DIR / "charts" / "results.json"
DEFAULT_GOLD_DIR = EVAL_DIR / "gold"

SEED = 20261119

# ------------------------------------------------------------------------- gold file headers
CONDITION_LABEL_COLUMNS = [
    "condition_id", "scheme_id", "attribute", "operator", "comparison_value", "logical_group_id",
    "evaluation_mode", "original_source_sentence", "gold_is_correct_yes_no", "gold_attribute", "gold_operator",
    "gold_value", "missing_condition_text", "reviewer", "notes",
]
PROFILE_COLUMNS = [
    "profile_id", "description", "state", "age", "gender", "social_category", "annual_family_income",
    "education_level", "current_course_level", "student_status", "disability", "occupation",
    "other_attributes_json", "language", "scheme_id", "expected_status", "expected_failed_conditions",
    "expected_unknown_conditions", "profile_type", "reviewer",
]
QUESTION_COLUMNS = ["question_id", "language", "question", "scheme_id", "gold_section_id", "answerable", "reviewer"]
CHECKLIST_COLUMNS = ["scheme_id", "checklist_key", "label", "official_document_name", "labeller", "notes"]
CLAIM_COLUMNS = [
    "claim_uid", "system", "question_id", "language", "question", "scheme_id", "gold_section_id", "answerable",
    "claim_no", "claim_text", "cited_section_id", "cited_quote",
    "label_supported", "label_citation_supports", "labeller", "notes",
]

# Decision labels shared by every system and the gold file.
DECISIONS = ("ELIGIBLE", "NOT_ELIGIBLE", "CANNOT_TELL")
GOLD_STATUS_ALIASES = {
    "ELIGIBLE": "ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "ELIGIBLE", "LIKELY_ELIGIBLE": "ELIGIBLE",
    "NOT_ELIGIBLE": "NOT_ELIGIBLE", "NOT_APPLICABLE": "NOT_ELIGIBLE",
    "CANNOT_TELL": "CANNOT_TELL", "POSSIBLY_ELIGIBLE": "CANNOT_TELL",
}
# SchemeSense statuses -> shared labels. "Likely eligible — verification required" is ELIGIBLE;
# NOT_APPLICABLE (scheme not for this applicant type) is NOT_ELIGIBLE.
ENGINE_TO_DECISION = {
    "ELIGIBLE": "ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "ELIGIBLE",
    "POSSIBLY_ELIGIBLE": "CANNOT_TELL", "NOT_ELIGIBLE": "NOT_ELIGIBLE", "NOT_APPLICABLE": "NOT_ELIGIBLE",
}

YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0"}
LIST_ATTRIBUTES = {"occupation", "registration_status", "existing_benefits", "employment_status"}


class GoldError(Exception):
    """A gold file problem that stops the run, with a message for the person filling it in."""


# ------------------------------------------------------------------------------------ CSV I/O
def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items() if k is not None} for r in csv.DictReader(f)]


def write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in columns})


def header_of(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return next(csv.reader(f), [])


def check_header(path: Path, expected: list[str]) -> None:
    got = header_of(path)
    missing = [c for c in expected if c not in got]
    if missing:
        raise GoldError(f"{path.name}: missing column(s) {', '.join(missing)}. Expected header: {', '.join(expected)}")


def yes_no(v: str) -> bool | None:
    v = v.strip().lower()
    return True if v in YES else False if v in NO else None


def sha256_of(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


# -------------------------------------------------------------------------------- gold loaders
@dataclass
class GoldProfile:
    profile_id: str
    description: str
    language: str
    profile_type: str
    profile: dict[str, Any]           # validated Profile dict (missing attribute = absent)
    state: str | None
    expectations: list[dict[str, Any]] = field(default_factory=list)
    # Facts SchemeSense's profile cannot hold: keys that are not profile attributes, and values outside
    # the data vocabulary. SchemeSense treats them as unknown; B2 (free text) receives them.
    extra_facts: dict[str, Any] = field(default_factory=dict)
    not_used_by_schemesense: list[str] = field(default_factory=list)


def _parse_value(attr: str, raw: str) -> Any:
    from app.vocab import PROFILE_FIELDS
    kind = PROFILE_FIELDS[attr][0]
    if kind == "number":
        return float(raw.replace(",", ""))
    if kind == "boolean":
        b = yes_no(raw)
        if b is None:
            raise ValueError(f"{attr}: {raw!r} is not yes/no")
        return b
    if kind == "enum_list":
        if raw.lower() in ("none", "[]", "-"):
            return []
        if raw.startswith("["):                       # JSON list, e.g. ["farmer"]
            v = json.loads(raw)
            if not isinstance(v, list):
                raise ValueError(f"{attr}: {raw!r} is not a list")
            return [str(x).strip() for x in v]
        return [p.strip() for p in raw.replace(",", ";").replace("|", ";").split(";") if p.strip()]
    return raw


def split_list(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,|]", s) if x.strip()]


PROFILE_ATTRIBUTE_COLUMNS = ["state", "age", "gender", "social_category", "annual_family_income", "education_level",
                             "current_course_level", "student_status", "disability", "occupation"]


def load_profiles(gold_dir: Path = GOLD_DIR) -> tuple[list[GoldProfile], list[str]]:
    """(profiles, problems). Rows with problems are left out and listed."""
    from pydantic import ValidationError

    from app.eligibility.models import Profile

    path = gold_dir / "gold_profiles.csv"
    if not path.is_file():
        return [], [f"{path} does not exist"]
    check_header(path, PROFILE_COLUMNS)
    rows = [r for r in read_csv(path) if any(r.values())]
    problems: list[str] = []
    by_id: dict[str, GoldProfile] = {}
    attrs_seen: dict[str, dict[str, Any]] = {}
    for i, r in enumerate(rows, 2):
        where = f"gold_profiles.csv line {i} ({r.get('profile_id') or 'no id'})"
        if not r["profile_id"] or not r["scheme_id"] or not r["expected_status"]:
            problems.append(f"{where}: profile_id, scheme_id and expected_status are required")
            continue
        status = GOLD_STATUS_ALIASES.get(r["expected_status"].upper())
        if status is None:
            problems.append(f"{where}: expected_status {r['expected_status']!r} is not one of {', '.join(DECISIONS)}")
            continue
        try:
            attrs: dict[str, Any] = {}
            raw_given: dict[str, Any] = {}
            for col in PROFILE_ATTRIBUTE_COLUMNS:
                if r[col]:
                    raw_given[col] = r[col]
                    attrs[col] = _parse_value(col, r[col])
            extra_facts: dict[str, Any] = {}
            if r["other_attributes_json"]:
                extra = json.loads(r["other_attributes_json"])
                if not isinstance(extra, dict):
                    raise ValueError("other_attributes_json must be a JSON object")
                overlap = set(extra) & set(attrs)
                if overlap:
                    raise ValueError(f"other_attributes_json repeats column(s) {sorted(overlap)}")
                for k, v in extra.items():
                    (attrs if k in Profile.model_fields else extra_facts)[k] = v
            # A value outside the data vocabulary is unknown to SchemeSense (never coerced, never "none").
            not_used = [f"{k} (not a SchemeSense profile attribute)" for k in extra_facts]
            for k in list(attrs):
                try:
                    Profile.model_validate({k: attrs[k]})
                except ValidationError:
                    extra_facts[k] = raw_given.get(k, attrs[k])
                    not_used.append(f"{k}={raw_given.get(k, attrs[k])!r} (value not in the data vocabulary)")
                    del attrs[k]
            prof = Profile.model_validate(attrs).model_dump(exclude_none=True, mode="json")
        except (ValueError, ValidationError, json.JSONDecodeError) as exc:
            problems.append(f"{where}: {exc}".splitlines()[0])
            continue
        pid = r["profile_id"]
        if pid in attrs_seen and attrs_seen[pid] != prof:
            problems.append(f"{where}: attributes differ from an earlier row of the same profile_id; row left out")
            continue
        attrs_seen[pid] = prof
        gp = by_id.setdefault(pid, GoldProfile(pid, r["description"], (r["language"] or "en").lower(),
                                               r["profile_type"] or "unspecified", prof, prof.get("state"),
                                               extra_facts=extra_facts, not_used_by_schemesense=not_used))
        gp.expectations.append({"scheme_id": r["scheme_id"], "expected": status,
                                "expected_failed": split_list(r["expected_failed_conditions"]),
                                "expected_unknown": split_list(r["expected_unknown_conditions"]),
                                "reviewer": r["reviewer"]})
    return list(by_id.values()), problems


def load_questions(gold_dir: Path = GOLD_DIR) -> tuple[list[dict[str, Any]], list[str]]:
    path = gold_dir / "gold_questions.csv"
    if not path.is_file():
        return [], [f"{path} does not exist"]
    check_header(path, QUESTION_COLUMNS)
    out, problems = [], []
    for i, r in enumerate((r for r in read_csv(path) if any(r.values())), 2):
        where = f"gold_questions.csv line {i} ({r.get('question_id') or 'no id'})"
        if not r["question_id"] or not r["question"]:
            problems.append(f"{where}: question_id and question are required")
            continue
        lang = (r["language"] or "en").lower()
        if lang not in ("en", "hi", "ta"):
            problems.append(f"{where}: language must be en, hi or ta")
            continue
        ans = yes_no(r["answerable"]) if r["answerable"] else None
        if r["answerable"] and ans is None:
            problems.append(f"{where}: answerable must be yes or no")
            continue
        out.append({**r, "language": lang, "answerable": ans})
    return out, problems


def load_condition_labels(gold_dir: Path = GOLD_DIR) -> tuple[list[dict[str, str]], list[str]]:
    path = gold_dir / "gold_condition_labels.csv"
    if not path.is_file():
        return [], [f"{path} does not exist"]
    check_header(path, CONDITION_LABEL_COLUMNS)
    return [r for r in read_csv(path) if any(r.values())], []


def load_checklist_labels(gold_dir: Path = GOLD_DIR) -> list[dict[str, str]]:
    path = gold_dir / "gold_checklists.csv"
    if not path.is_file():
        return []
    check_header(path, CHECKLIST_COLUMNS)
    return [r for r in read_csv(path) if any(r.values())]


# ---------------------------------------------------------------------------------- run folders
def new_run_dir() -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = RUNS_DIR / stamp
    path.mkdir(exist_ok=False)            # never overwrite an earlier run
    return path


def latest_run_dir() -> Path | None:
    if not RUNS_DIR.is_dir():
        return None
    runs = sorted(p for p in RUNS_DIR.iterdir() if p.is_dir() and (p / "manifest.json").is_file())
    return runs[-1] if runs else None


def write_new(path: Path, text: str) -> Path:
    """Write a file without overwriting: an existing one is kept under a timestamped name first."""
    if path.exists():
        stamp = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y%m%d_%H%M%S")
        path.rename(path.with_name(f"{path.stem}.superseded_{stamp}{path.suffix}"))
    path.write_text(text, encoding="utf-8")
    return path


def environment() -> dict[str, Any]:
    """Versions and settings that a result depends on."""
    from app.config import get_settings

    def ver(pkg: str) -> str | None:
        try:
            return metadata.version(pkg)
        except metadata.PackageNotFoundError:
            return None

    s = get_settings()
    return {
        "python": sys.version.split()[0], "platform": f"{platform.system()} {platform.machine()}",
        "packages": {p: ver(p) for p in ("fastapi", "sqlalchemy", "pydantic", "orjson", "torch",
                                         "sentence-transformers", "transformers", "networkx", "httpx")},
        "embedding_model": s.embedding_model, "embedding_dim": s.embedding_dim,
        "llm_provider_setting": s.llm_provider or "none", "llm_model_setting": s.llm_model or None,
        "seed": SEED,
    }
