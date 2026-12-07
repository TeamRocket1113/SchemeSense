"""Scholarship set, conflict clauses and stated benefit amounts, precomputed once at startup.

Scholarship set (rule 16): the scheme has the category "Education & Learning", or its name or tags
contain scholarship / fellowship / freeship / stipend.

Conflict clauses, only for schemes in the scholarship set, from two sources:
  * structured: `attribute = existing_benefits`, `operator = not_in` (all three values in the data:
    other_scholarship, other_similar_scheme_benefit, other_pension; the clause value is kept so the
    UI can show which benefit the clause names);
  * sentence: a self-declaration or exclusion condition whose `original_source_sentence` says the
    applicant must not be availing / receiving / getting / drawing / holding / in receipt of / entitled
    to another (or any other, or similar) scholarship, fellowship, stipend, freeship or financial
    assistance, or says "only one scholarship" (fellowship, ...).

Nothing here decides whether a combination is allowed: a clause is shown with its source sentence
and a link to the official page.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db import SCHEMA

SCHOLARSHIP_CATEGORY = "education_learning"   # value_normalized of "Education & Learning"
NAME_OR_TAG = re.compile(r"scholarship|fellowship|freeship|stipend", re.I)

_BENEFIT = r"(?:scholarships?|scholar|fellowships?|stipends?|freeships?|financial\s+assistance)"
CONFLICT_SENTENCE_PATTERNS: tuple[re.Pattern[str], ...] = (
    # "... not be receiving any other scholarship", "will not hold any other scholarship/stipend",
    # "not in receipt of any other financial assistance", "not be entitled for any other scholarship"
    re.compile(
        r"\bnot\b[^.;]{0,40}?\b(?:be\s+)?"
        r"(?:availing|avail(?:ed)?|receiving|in\s+receipt\s+of|getting|drawing|hold(?:ing)?|entitled\s+(?:to|for))\b"
        r"[^.;]{0,50}?\b(?:any\s+other|other|another|similar|any)\b[^.;]{0,40}?\b" + _BENEFIT, re.I),
    # "A student can avail of only one scholarship ..."
    re.compile(r"\bonly\s+one\s+" + _BENEFIT, re.I),
)

CLAUSE_STRUCTURED = "existing_benefits_not_in"
CLAUSE_SENTENCE = "source_sentence"

OUTLAY_FLAG = "scheme_outlay_or_implausible_amount_not_a_per_beneficiary_benefit"


def matches_conflict_sentence(sentence: str) -> bool:
    return any(p.search(sentence) for p in CONFLICT_SENTENCE_PATTERNS)


@dataclass(frozen=True, slots=True)
class ConflictClause:
    condition_id: str
    scheme_id: str
    clause_type: str                 # CLAUSE_STRUCTURED | CLAUSE_SENTENCE
    benefit_values: tuple[str, ...]  # structured clauses: the existing_benefits values; else ()
    clause_text: str                 # original_source_sentence, verbatim
    source_section_id: str | None
    evaluation_mode: str
    is_mandatory: bool
    is_exclusion: bool


@dataclass(frozen=True, slots=True)
class StatedBenefit:
    benefit_id: str
    scheme_id: str
    benefit_type: str
    frequency: str | None
    amount: float | None
    minimum_amount: float | None
    maximum_amount: float | None
    is_scheme_outlay: bool
    original_source_sentence: str
    source_section_id: str | None


@dataclass(frozen=True, slots=True, eq=False)
class ScholarshipIndex:
    scholarship_ids: frozenset[str]
    clauses: Mapping[str, tuple[ConflictClause, ...]]       # scheme_id -> clauses (scholarships only)
    benefits: Mapping[str, tuple[StatedBenefit, ...]]       # scheme_id -> benefit rows with a stated amount

    def is_scholarship(self, scheme_id: str) -> bool:
        return scheme_id in self.scholarship_ids


def _num(v: Any) -> float | None:
    if v is None:
        return None
    return float(v) if isinstance(v, Decimal) else float(v)


def _split_pipe(v: str | None) -> list[str]:
    return [p for p in (v or "").split("|") if p]


def is_scholarship_row(scheme_name: str, tags: str | None, category_values: set[str]) -> bool:
    return (SCHOLARSHIP_CATEGORY in category_values
            or bool(NAME_OR_TAG.search(scheme_name or ""))
            or bool(NAME_OR_TAG.search(tags or "")))


def build_index(schemes: list[Mapping[str, Any]], categories: Mapping[str, set[str]],
                conditions: list[Mapping[str, Any]], benefits: list[Mapping[str, Any]]) -> ScholarshipIndex:
    ids = frozenset(s["scheme_id"] for s in schemes
                    if is_scholarship_row(s["scheme_name"], s["tags"], categories.get(s["scheme_id"], set())))

    clauses: dict[str, list[ConflictClause]] = defaultdict(list)
    for c in conditions:
        sid = c["scheme_id"]
        if sid not in ids:
            continue
        if c["attribute"] == "existing_benefits" and c["operator"] == "not_in":
            raw = c["comparison_value"]
            values = tuple(raw) if isinstance(raw, list) else ((raw,) if raw else ())
            ctype = CLAUSE_STRUCTURED
        elif ((c["evaluation_mode"] == "self_declaration" or c["is_exclusion"])
              and matches_conflict_sentence(c["original_source_sentence"] or "")):
            values, ctype = (), CLAUSE_SENTENCE
        else:
            continue
        clauses[sid].append(ConflictClause(
            condition_id=c["condition_id"], scheme_id=sid, clause_type=ctype, benefit_values=values,
            clause_text=c["original_source_sentence"], source_section_id=c["source_section_id"] or None,
            evaluation_mode=c["evaluation_mode"], is_mandatory=bool(c["is_mandatory"]),
            is_exclusion=bool(c["is_exclusion"]),
        ))

    stated: dict[str, list[StatedBenefit]] = defaultdict(list)
    for b in benefits:
        if b["scheme_id"] not in ids:
            continue
        amt, lo, hi = _num(b["amount"]), _num(b["minimum_amount"]), _num(b["maximum_amount"])
        if amt is None and lo is None and hi is None:
            continue
        stated[b["scheme_id"]].append(StatedBenefit(
            benefit_id=b["benefit_id"], scheme_id=b["scheme_id"], benefit_type=b["benefit_type"],
            frequency=b["frequency"] or None, amount=amt, minimum_amount=lo, maximum_amount=hi,
            is_scheme_outlay=OUTLAY_FLAG in _split_pipe(b["extraction_flags"]),
            original_source_sentence=b["original_source_sentence"],
            source_section_id=b["source_section_id"] or None,
        ))

    return ScholarshipIndex(
        scholarship_ids=ids,
        clauses=MappingProxyType({k: tuple(v) for k, v in clauses.items()}),
        benefits=MappingProxyType({k: tuple(v) for k, v in stated.items()}),
    )


def load_index(engine: Engine) -> ScholarshipIndex:
    with engine.connect() as conn:
        schemes = [dict(r._mapping) for r in conn.execute(text(
            f"SELECT scheme_id, scheme_name, tags FROM {SCHEMA}.schemes ORDER BY scheme_id"))]
        categories: dict[str, set[str]] = defaultdict(set)
        for r in conn.execute(text(
                f"SELECT scheme_id, value_normalized FROM {SCHEMA}.scheme_categories WHERE mapping_type = 'category'")):
            categories[r.scheme_id].add(r.value_normalized)
        conditions = [dict(r._mapping) for r in conn.execute(text(
            f"SELECT condition_id, scheme_id, attribute, operator, comparison_value, evaluation_mode, is_mandatory, "
            f"is_exclusion, original_source_sentence, source_section_id "
            f"FROM {SCHEMA}.scheme_conditions ORDER BY scheme_id, condition_id"))]
        benefits = [dict(r._mapping) for r in conn.execute(text(
            f"SELECT benefit_id, scheme_id, benefit_type, frequency, amount, minimum_amount, maximum_amount, "
            f"extraction_flags, original_source_sentence, source_section_id "
            f"FROM {SCHEMA}.scheme_benefits ORDER BY scheme_id, benefit_order, benefit_id"))]
    return build_index(schemes, categories, conditions, benefits)
