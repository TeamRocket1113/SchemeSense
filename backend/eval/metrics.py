"""Compute every evaluation metric for one run folder and write results.json + REPORT.md.

    python -m eval.metrics [--run eval/runs/<timestamp>] [--latency-runs 200] [--warmup 20] [--skip-latency]

Reads the raw outputs from eval.run_systems (decisions.jsonl, questions.jsonl, manifest.json) and the
gold files. Metrics that need no gold data or LLM run every time: latency, follow-up efficiency on
synthetic start profiles, and checklist merge checks. Anything that cannot be computed is null in
results.json, and REPORT.md says why. Nothing is estimated.

Citation coverage and unsupported claims are human-judged. The first metrics run exports
claims_to_label.csv into the run folder. Fill its label columns (or save a filled copy as
claims_labelled.csv) and run metrics again.

Files written into the run folder: results.json (exact structure of charts/results.json),
metrics_full.json (every number with its sample size), REPORT.md, latency_samples.json and
claims_to_label.csv. An existing file is kept under a .superseded_<time> name, never overwritten.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text

from eval.common import (
    CLAIM_COLUMNS, RESULTS_TEMPLATE, SEED, GoldError, environment, latest_run_dir, load_checklist_labels,
    load_condition_labels, load_profiles, read_csv, write_csv, write_new, yes_no,
)

SYSTEMS = ("ours", "B1", "B2", "B3")
KS = (5, 10)
PM_USP = "62f086cf0d19ad9bf55aaf8a"
PMAY_G = "62ac1088144a74bd6d761ad7"


def ratio(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def pctl(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return round(s[min(len(s) - 1, round(q * (len(s) - 1)))], 1)


def nulled(reason: str, **extra) -> dict:
    return {"value": None, "reason": reason, **extra}


def read_jsonl(p: Path) -> list[dict]:
    if not p.is_file():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


# ------------------------------------------------------------------- 1. condition extraction
def extraction(conn) -> dict:
    rows, problems = load_condition_labels()
    if not rows:
        return nulled("gold_condition_labels.csv has no rows", problems=problems)
    labelled_rows = [r for r in rows if r["condition_id"]]
    missed = [r for r in rows if not r["condition_id"] and r["missing_condition_text"]]
    by_scheme = defaultdict(list)
    for r in labelled_rows:
        by_scheme[r["scheme_id"]].append(r)
    bad_values = [r["condition_id"] for r in labelled_rows
                  if r["gold_is_correct_yes_no"] and yes_no(r["gold_is_correct_yes_no"]) is None]
    complete = {sid for sid, rs in by_scheme.items() if all(yes_no(r["gold_is_correct_yes_no"]) is not None for r in rs)}
    started = {sid for sid, rs in by_scheme.items() if any(r["gold_is_correct_yes_no"] for r in rs)}
    if not complete:
        return nulled(f"no scheme has every condition labelled in gold_is_correct_yes_no ({len(started)} started, "
                      f"{len(by_scheme)} pre-filled)", invalid_labels=bad_values[:20])
    states = dict(conn.execute(text("SELECT scheme_id, state FROM schemesense.schemes WHERE scheme_id = ANY(:i)"),
                               {"i": sorted(complete)}).all())

    def prf(rs_conds, rs_missed) -> dict:
        tp = sum(yes_no(r["gold_is_correct_yes_no"]) is True for r in rs_conds)
        fp = sum(yes_no(r["gold_is_correct_yes_no"]) is False for r in rs_conds)
        fn = len(rs_missed)
        p, rc = ratio(tp, tp + fp), ratio(tp, tp + fn)
        f1 = round(2 * p * rc / (p + rc), 4) if p and rc else (0.0 if p == 0 or rc == 0 else None)
        return {"precision": p, "recall": rc, "f1": f1, "correct": tp, "incorrect": fp, "missed": fn,
                "schemes": len({r["scheme_id"] for r in rs_conds})}

    used = [r for r in labelled_rows if r["scheme_id"] in complete]
    used_missed = [r for r in missed if r["scheme_id"] in complete]
    out = {"value": prf(used, used_missed), "n_conditions": len(used), "n_missed_rows": len(used_missed),
           "by_evaluation_mode": {m: prf([r for r in used if r["evaluation_mode"] == m], [])
                                  for m in sorted({r["evaluation_mode"] for r in used})},
           "by_state": {}, "excluded_incomplete_schemes": len(by_scheme) - len(complete),
           "invalid_labels": bad_values[:20],
           "note": "Recall counts only requirements a reviewer listed in missing_condition_text for fully labelled "
                   "schemes; by_evaluation_mode reports precision only (missed rows have no mode)."}
    for st in sorted(set(states.values())):
        ids = {s for s, v in states.items() if v == st}
        out["by_state"][st] = prf([r for r in used if r["scheme_id"] in ids],
                                  [r for r in used_missed if r["scheme_id"] in ids])
    return out


# ------------------------------------------------------------------------ 2-3. decisions
def decisions(decs: list[dict], manifest: dict) -> tuple[dict, dict]:
    if not decs:
        r = "no gold profiles were run (gold_profiles.csv empty when eval.run_systems ran)"
        return {s: nulled(r) for s in SYSTEMS}, nulled(r)
    acc: dict[str, Any] = {}
    for s in SYSTEMS:
        if not manifest["systems"].get(s, {}).get("run"):
            acc[s] = nulled(manifest["systems"].get(s, {}).get("reason") or "not run")
            continue
        rows = [d for d in decs if s in d.get("systems", {})]
        errors = [d for d in rows if "error" in d["systems"][s]]
        scored = [d for d in rows if "error" not in d["systems"][s]]
        if not scored:
            acc[s] = nulled(f"every call failed ({len(errors)} errors)")
            continue

        def a(rs):
            ok = sum(d["systems"][s].get("decision") == d["expected"] for d in rs)
            return {"accuracy": ratio(ok, len(rs)), "correct": ok, "n": len(rs)}

        by = lambda key: {k: a([d for d in scored if (d.get(key) or "unknown") == k])  # noqa: E731
                          for k in sorted({d.get(key) or "unknown" for d in scored})}
        confusion = {e: dict(Counter(str(d["systems"][s].get("decision")) for d in scored if d["expected"] == e))
                     for e in sorted({d["expected"] for d in scored})}
        acc[s] = {"value": a(scored)["accuracy"], **a(scored), "errors": len(errors),
                  "unparsed": sum(d["systems"][s].get("decision") is None for d in scored),
                  "by_state": by("state"), "by_profile_type": by("profile_type"), "by_language": by("language"),
                  "confusion_expected_to_predicted": confusion}

    rows = [d for d in decs if "error" not in d.get("systems", {}).get("ours", {"error": 1})
            and d["systems"]["ours"]["decision"] == d["expected"] and d["expected"] in ("NOT_ELIGIBLE", "CANNOT_TELL")
            and (d["expected_failed"] if d["expected"] == "NOT_ELIGIBLE" else d["expected_unknown"])]
    if not rows:
        faith = nulled("no correctly decided NOT_ELIGIBLE / CANNOT_TELL gold row lists expected_failed_conditions "
                       "or expected_unknown_conditions")
    else:
        ok, mism, levels = 0, [], Counter()
        for d in rows:
            o = d["systems"]["ours"]
            failed = d["expected"] == "NOT_ELIGIBLE"
            gold = d["expected_failed"] if failed else d["expected_unknown"]
            # Gold may list condition ids or attribute names; compare at the level it uses.
            if all(_COND_ID.match(g) for g in gold):
                level, named = "condition_id", o["failed"] if failed else o["unknown"]
            else:
                level = "attribute"
                named = o.get("failed_attributes" if failed else "unknown_attributes", [])
            levels[level] += 1
            if set(named) == set(gold):
                ok += 1
            else:
                mism.append({"profile_id": d["profile_id"], "scheme_id": d["scheme_id"], "level": level,
                             "gold": sorted(gold), "named": sorted(named)})
        faith = {"value": ratio(ok, len(rows)), "faithful": ok, "n": len(rows), "compared_at": dict(levels),
                 "mismatches": mism[:25],
                 "definition": "for correctly decided NOT_ELIGIBLE / CANNOT_TELL rows, the explanation names exactly "
                               "the gold failed / unknown conditions (by condition id, or by attribute when the gold "
                               "lists attribute names)"}
    return acc, faith


_COND_ID = re.compile(r"^[0-9a-f]{24}-c\d+$")


# ------------------------------------------------------------- 2b. decision accuracy, split
def rule_verdicts(label_rows: list[dict], scheme_conditions: dict[str, set[str]]) -> dict[str, str]:
    """Per scheme, from gold_condition_labels.csv (human labels only, never from decision outcomes):
    - "correct": every extracted condition of the scheme is labelled yes and no missed requirement is listed
    - "errors": at least one condition is labelled no, or a missed requirement is listed
    - "unlabelled": anything else (not in the sheet, or some condition still unlabelled)"""
    by_scheme: dict[str, list[dict]] = defaultdict(list)
    for r in label_rows:
        by_scheme[r["scheme_id"]].append(r)
    out = {}
    for sid, conds in scheme_conditions.items():
        rows = by_scheme.get(sid, [])
        labels = {r["condition_id"]: yes_no(r["gold_is_correct_yes_no"]) for r in rows if r["condition_id"]}
        missed = any(not r["condition_id"] and r.get("missing_condition_text") for r in rows)
        if missed or any(v is False for v in labels.values()):
            out[sid] = "errors"
        elif conds and all(labels.get(c) is True for c in conds):
            out[sid] = "correct"
        else:
            out[sid] = "unlabelled"
    return out


def decision_split(decs: list[dict], label_rows: list[dict], scheme_conditions: dict[str, set[str]]) -> dict:
    """Decision accuracy of `ours` on subsets defined before looking at any outcome:
    - profile coverage: rows whose gold profile holds only facts SchemeSense's profile can express
      (decisions.jsonl `not_used_by_schemesense` is empty) vs rows with extra facts
    - rule quality: rows whose scheme's extracted rules a person labelled all correct, vs rules
      with a labelled error, vs not (fully) labelled
    - engine accuracy: rules labelled correct AND the profile fully expressible. This isolates the
      decision logic from extraction errors and missing profile fields.
    End-to-end accuracy (section 2) stays the headline number; these explain the gap."""
    rows = [d for d in decs if "error" not in d.get("systems", {}).get("ours", {"error": 1})]
    if not rows:
        return nulled("no gold row was decided by ours")
    verdict = rule_verdicts(label_rows, scheme_conditions)

    def a(rs: list[dict], why_empty: str) -> dict:
        if not rs:
            return nulled(why_empty, n=0)
        ok = sum(d["systems"]["ours"]["decision"] == d["expected"] for d in rs)
        return {"value": ratio(ok, len(rs)), "correct": ok, "n": len(rs), "share_of_rows": ratio(len(rs), len(rows))}

    expressible = [d for d in rows if not d.get("not_used_by_schemesense")]
    extra = [d for d in rows if d.get("not_used_by_schemesense")]
    rule = lambda v: [d for d in rows if verdict.get(d["scheme_id"]) == v]  # noqa: E731
    unlabelled = sorted({d["scheme_id"] for d in rows if verdict.get(d["scheme_id"]) == "unlabelled"})
    need = f"label every condition of the gold-profile schemes in gold_condition_labels.csv ({len(unlabelled)} " \
           f"schemes not fully labelled; `python -m eval.prefill_gold --add-profile-schemes` adds their rows)"
    return {
        "value": a([d for d in rule("correct") if not d.get("not_used_by_schemesense")],
                   "no row has both human-verified rules and a fully expressible profile; " + need)["value"],
        "end_to_end": a(rows, ""),
        "profile_expressible": a(expressible, "every gold profile holds a fact SchemeSense's profile cannot express"),
        "profile_has_extra_facts": a(extra, "no gold profile holds facts outside SchemeSense's profile"),
        "rules_verified_correct": a(rule("correct"), need),
        "rules_with_labelled_error": a(rule("errors"), "no gold-profile scheme has a condition labelled wrong"),
        "rules_not_labelled": a(rule("unlabelled"), "every gold-profile scheme is fully labelled"),
        "engine_accuracy": a([d for d in rule("correct") if not d.get("not_used_by_schemesense")],
                             "no row has both human-verified rules and a fully expressible profile; " + need),
        "schemes_by_rule_verdict": dict(Counter(verdict.get(s, "unlabelled") for s in {d["scheme_id"] for d in rows})),
        "schemes_not_labelled": unlabelled,
        "definition": "subsets are fixed by the gold files before any outcome is seen: profile_expressible = the gold "
                      "row has no fact outside SchemeSense's profile attributes or vocabulary; rules_verified_correct "
                      "= every extracted condition of the scheme labelled yes in gold_condition_labels.csv and no "
                      "missed requirement listed; engine_accuracy = both. A row that fails a subset is never dropped "
                      "because it was decided wrongly.",
    }


# --------------------------------------------------------------------------- 4. retrieval
def retrieval(qs: list[dict]) -> dict:
    rows = [q for q in qs if q.get("gold_section_id") and "ours_search" in q.get("systems", {})
            and "error" not in q["systems"]["ours_search"]]
    if not rows:
        return nulled("no gold question with gold_section_id was run")
    per: dict[str, Any] = {}
    for lang in sorted({q["language"] for q in rows}):
        rs = [q for q in rows if q["language"] == lang]
        res = {"n": len(rs)}
        for k in KS:
            sch = sec = 0
            for q in rs:
                items = q["systems"]["ours_search"]["items"][:k]
                gold_scheme = q.get("gold_section_scheme_id") or q.get("scheme_id")
                sch += any(it["scheme_id"] == gold_scheme for it in items)
                sec += any(q["gold_section_id"] in it["section_ids"] for it in items)
            res[f"scheme_recall@{k}"] = ratio(sch, len(rs))
            res[f"section_recall@{k}"] = ratio(sec, len(rs))
        res["modes"] = sorted({q["systems"]["ours_search"]["mode"] for q in rs})
        per[lang] = res
    return {"value": per, "definition": "scheme_recall@k: the gold section's scheme is among the top k schemes; "
                                        "section_recall@k: the gold section is among the sections shown for them"}


# ------------------------------------------------------------------------ 5. claims
_BULLET = re.compile(r"^\s*-\s+(.*?)\s*((?:\[\d+\]\s*)+)?$")
_MARK = re.compile(r"\[(\d+)\]")
_SENT = re.compile(r"(?<=[.!?।])\s+|\n+")


def split_claims(system: str, rec: dict) -> list[dict]:
    answer = rec.get("answer") or ""
    if system == "B2":
        parts = [re.sub(r"^\s*[-*•\d.)]+\s*", "", p).strip() for p in _SENT.split(answer)]
        return [{"text": p, "cites": []} for p in parts if len(p.split()) >= 3]
    out = []
    for line in answer.splitlines():
        m = _BULLET.match(line)
        if m:
            out.append({"text": m.group(1).strip(), "cites": [int(x) for x in _MARK.findall(m.group(2) or "")]})
    return out


def export_claims(run_dir: Path, qs: list[dict]) -> tuple[Path | None, int]:
    path = run_dir / "claims_to_label.csv"
    if path.exists():
        return path, len(read_csv(path))
    rows = []
    for q in qs:
        for system in ("ours", "B2", "B3"):
            rec = q["systems"].get(system)
            if not rec or "error" in rec:
                continue
            cites = {c["n"]: c for c in rec.get("citations", [])}
            for i, c in enumerate(split_claims(system, rec), 1):
                cit = cites.get(c["cites"][0]) if c["cites"] else None
                rows.append({"claim_uid": f"{q['question_id']}:{system}:{i}", "system": system,
                             "question_id": q["question_id"], "language": q["language"], "question": q["question"],
                             "scheme_id": q["scheme_id"], "gold_section_id": q["gold_section_id"],
                             "answerable": {True: "yes", False: "no"}.get(q["answerable"], ""),
                             "claim_no": i, "claim_text": c["text"],
                             "cited_section_id": cit["section_id"] if cit else "",
                             "cited_quote": cit["quote"] if cit else ""})
    if not rows:
        return None, 0
    write_csv(path, CLAIM_COLUMNS, rows)
    return path, len(rows)


def claims(run_dir: Path, qs: list[dict], manifest: dict) -> tuple[dict, dict, dict]:
    path, n = export_claims(run_dir, qs)
    if path is None:
        r = "no chat answers with claims in this run (gold_questions.csv empty, or every answer was 'not in the source')"
        return {s: nulled(r) for s in ("ours", "B2", "B3")}, {s: nulled(r) for s in ("ours", "B3")}, {"exported": 0}
    labelled_path = run_dir / "claims_labelled.csv"
    src = labelled_path if labelled_path.is_file() else path
    rows = read_csv(src)
    unsupported, coverage = {}, {}
    for s in ("ours", "B2", "B3"):
        if not manifest["systems"].get(s, {}).get("run"):
            reason = manifest["systems"].get(s, {}).get("reason") or "not run"
            unsupported[s] = nulled(reason)
            if s != "B2":
                coverage[s] = nulled(reason)
            continue
        rs = [r for r in rows if r["system"] == s]
        lab = [r for r in rs if r["label_supported"].lower() in ("yes", "no", "partly")]
        if not lab:
            reason = (f"{len(rs)} claims exported to {path.name}; none labelled yet" if rs
                      else "no claims from this system")
            unsupported[s] = nulled(reason, exported=len(rs))
            if s != "B2":
                coverage[s] = nulled(reason, exported=len(rs))
            continue
        n_no = sum(r["label_supported"].lower() == "no" for r in lab)
        n_partly = sum(r["label_supported"].lower() == "partly" for r in lab)
        unsupported[s] = {"value": ratio(n_no, len(lab)), "unsupported": n_no, "partly": n_partly, "n": len(lab),
                          "exported": len(rs), "unsupported_or_partly": ratio(n_no + n_partly, len(lab))}
        if s != "B2":
            n_cov = sum(r["label_citation_supports"].lower() == "yes" for r in lab)
            coverage[s] = {"value": ratio(n_cov, len(lab)), "supported_by_citation": n_cov, "n": len(lab)}
    return unsupported, coverage, {"exported": n, "file": path.name, "labels_read_from": src.name}


def not_in_source(qs: list[dict]) -> dict:
    rows = [q for q in qs if q.get("answerable") is False and "error" not in q["systems"].get("ours", {"error": 1})]
    if not rows:
        return nulled("no gold question marked answerable = no was run")
    from app.disclaimers import NOT_IN_SOURCE
    ok = sum((q["systems"]["ours"].get("answer") or "").strip().startswith(NOT_IN_SOURCE)
             or bool(q["systems"]["ours"].get("not_in_source")) for q in rows)
    return {"value": ratio(ok, len(rows)), "correct": ok, "n": len(rows),
            "definition": "unanswerable questions answered exactly 'This information is not available in the source.'"}


# -------------------------------------------------------------------- 6. follow-up efficiency
def follow_up_curves(engine, truths: list[tuple[str, dict]]) -> dict:
    from app.eligibility.followup import follow_up
    from app.eligibility.models import EligibilityStatus
    from app.vocab import PROFILE_FIELDS

    def unresolved(p):
        return sum(r.status == EligibilityStatus.POSSIBLY_ELIGIBLE for r in engine.evaluate_all(p).values())

    smart_all, fixed_all, per = [], [], []
    for name, truth in truths:
        start = {"state": truth["state"]}
        order = [a for a in PROFILE_FIELDS if a not in start]
        # smart: one question at a time, answered from the truth or skipped
        p, skipped, smart = dict(start), set(), [unresolved(start)]
        for _ in range(len(order)):
            fu = follow_up(engine, p, skipped=skipped)
            if fu["done"]:
                break
            a = fu["question"]["attribute"]
            if truth.get(a) is not None:
                p[a] = truth[a]
            else:
                skipped.add(a)
            smart.append(unresolved(p))
        asked_smart = len(smart) - 1
        smart += [smart[-1]] * (len(order) + 1 - len(smart))
        # fixed: the questionnaire order of the profile form (app.vocab.PROFILE_FIELDS)
        p, fixed = dict(start), [unresolved(start)]
        for a in order:
            if truth.get(a) is not None:
                p[a] = truth[a]
            fixed.append(unresolved(p))
        smart_all.append(smart)
        fixed_all.append(fixed)
        per.append({"profile": name, "state": truth["state"], "questions_smart_until_done": asked_smart,
                    "questionnaire_length": len(order), "final_unresolved": fixed[-1],
                    "smart_final_equals_fixed_final": smart[-1] == fixed[-1]})
    mean = lambda curves: [round(statistics.mean(c[i] for c in curves), 2) for i in range(len(curves[0]))]  # noqa: E731
    return {"smart": mean(smart_all), "fixed": mean(fixed_all), "n_profiles": len(truths), "profiles": per,
            "definition": "mean number of POSSIBLY_ELIGIBLE (unresolved) schemes in the profile's state + Central "
                          "after q questions (index q = 0..N); start profile = state only; an attribute the "
                          "profile has no value for is skipped and still counts as a question"}


def follow_up_section(engine) -> dict:
    from tests.scenario_profiles import HH_FARMER, HH_GRANDPARENT, HH_STUDENT, WIDOW
    from tests.scenarios.test_followup_efficiency import TRUTH

    synthetic = [("tn_student_full", TRUTH.to_engine_dict()), ("up_student", HH_STUDENT.to_engine_dict()),
                 ("up_farmer", HH_FARMER.to_engine_dict()), ("up_grandparent", HH_GRANDPARENT.to_engine_dict()),
                 ("rj_widow", WIDOW.to_engine_dict())]
    out = {"synthetic": follow_up_curves(engine, synthetic)}
    profiles, _ = load_profiles()
    gold = [(p.profile_id, p.profile) for p in profiles if p.profile.get("state")]
    out["gold"] = follow_up_curves(engine, gold) if gold else nulled("no gold profile with a state")
    out["basis_for_results_json"] = "gold" if gold else "synthetic"
    return out


# ------------------------------------------------------------------------- 7. checklist
def checklist_checks(client, conn, n_sets: int = 50, size: int = 5) -> dict:
    rng = random.Random(SEED)
    pool = sorted(r[0] for r in conn.execute(text(
        "SELECT DISTINCT scheme_id FROM schemesense.documents_required WHERE include_in_checklist")))
    rank = {"mandatory": 3, "conditional": 2, "optional": 1}
    failures, passed = [], 0
    for i in range(n_sets):
        ids = rng.sample(pool, size)
        body = client.post("/api/checklist", json={"scheme_ids": ids}).json()
        rows = conn.execute(text(
            "SELECT scheme_id, checklist_key, requirement_type FROM schemesense.documents_required "
            "WHERE scheme_id = ANY(:i) AND include_in_checklist"), {"i": ids}).all()
        want = defaultdict(lambda: defaultdict(set))
        for r in rows:
            want[r.checklist_key][r.scheme_id].add(r.requirement_type)
        keys = [it["checklist_key"] for it in body["items"]]
        problems = []
        if len(keys) != len(set(keys)):
            problems.append("duplicate checklist_key")
        if set(keys) != set(want):
            problems.append("item keys differ from the include_in_checklist rows")
        for it in body["items"]:
            w = want.get(it["checklist_key"], {})
            if {rb["scheme_id"] for rb in it["required_by"]} != set(w):
                problems.append(f"{it['checklist_key']}: required_by differs from the database")
            strongest = max((max(rank[t] for t in ts) for ts in w.values()), default=0)
            if rank.get(it["requirement_level"]) != strongest:
                problems.append(f"{it['checklist_key']}: level is not the strongest across schemes")
        if problems:
            failures.append({"set": i, "scheme_ids": ids, "problems": problems[:5]})
        else:
            passed += 1
    return {"value": ratio(passed, n_sets), "sets_passed": passed, "n_sets": n_sets, "schemes_per_set": size,
            "seed": SEED, "failures": failures[:10],
            "checks": "no duplicate keys; keys = include_in_checklist rows; required_by = schemes with a row for the "
                      "key; level = strongest requirement_type across schemes"}


def checklist_pr(client) -> dict:
    rows = load_checklist_labels()
    if not rows:
        return nulled("gold_checklists.csv has no rows")
    if not any(r["label"] in ("correct", "incorrect", "missed") for r in rows):
        return checklist_pr_document_list(client, rows)
    by = defaultdict(list)
    for r in rows:
        by[r["scheme_id"]].append(r)
    used, incomplete = [], []
    for sid, rs in by.items():
        shown = {it["checklist_key"] for it in client.post("/api/checklist", json={"scheme_ids": [sid]}).json()["items"]}
        labelled = {r["checklist_key"] for r in rs if r["checklist_key"] and r["label"] in ("correct", "incorrect")}
        if shown - labelled:
            incomplete.append(sid)
        else:
            used += rs
    if not used:
        return nulled("no scheme has every checklist item labelled", incomplete_schemes=incomplete)
    n = Counter(r["label"] for r in used)
    p, rc = ratio(n["correct"], n["correct"] + n["incorrect"]), ratio(n["correct"], n["correct"] + n["missed"])
    return {"value": {"precision": p, "recall": rc}, "counts": dict(n), "schemes": len({r["scheme_id"] for r in used}),
            "excluded_incomplete_schemes": incomplete}


def checklist_pr_document_list(client, rows: list[dict]) -> dict:
    """Gold file as a list of the documents each scheme's official page requires (one row per document,
    checklist_key = the matching SchemeSense key). Micro-averaged over schemes:
    precision = |shown ∩ gold| / |shown|, recall = |shown ∩ gold| / |gold|."""
    gold = defaultdict(set)
    for r in rows:
        if r["checklist_key"]:
            gold[r["scheme_id"]].add(r["checklist_key"])
    tp = n_shown = n_gold = 0
    per = {}
    for sid, g in sorted(gold.items()):
        resp = client.post("/api/checklist", json={"scheme_ids": [sid]})
        if resp.status_code != 200:
            per[sid] = {"error": f"HTTP {resp.status_code}"}
            continue
        shown = {it["checklist_key"] for it in resp.json()["items"]}
        hit = shown & g
        tp, n_shown, n_gold = tp + len(hit), n_shown + len(shown), n_gold + len(g)
        per[sid] = {"shown": len(shown), "gold": len(g), "matched": len(hit),
                    "missed_keys": sorted(g - shown), "extra_keys": sorted(shown - g)}
    return {"value": {"precision": ratio(tp, n_shown), "recall": ratio(tp, n_gold)},
            "counts": {"matched": tp, "shown": n_shown, "gold": n_gold}, "schemes": len(per), "per_scheme": per,
            "format": "gold document list (label column holds document names, not correct/incorrect/missed)"}


# ---------------------------------------------------------------------------- 8. latency
def latency(client, runs: int, warmup: int, live_url: str) -> tuple[dict, dict]:
    import httpx

    from app.search import embedder as emb_mod
    from eval.perf_report import CHAT_QUESTIONS, chat_first_token_ms
    from eval.search_cases import CASES, LANGS
    from tests.scenario_profiles import SCENARIO_PROFILES

    prof = lambda n: SCENARIO_PROFILES[n].model_dump(exclude_none=True, mode="json")  # noqa: E731
    eval_profiles = [prof(n) for n in ("tn_student", "household_farmer", "widow", "tn_student_no_income",
                                       "person_with_disability")]
    explain_cases = [(PM_USP, prof("tn_student")), (PMAY_G, prof("household_farmer"))]
    whatif_cases = [{"profile": prof("tn_student_high_income"), "changes": {"annual_family_income": 250000}},
                    {"profile": prof("widow"), "changes": {"age": 60}}]
    queries = [(getattr(c, lang), lang) for c in CASES for lang in LANGS]

    def ok(r):
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")

    def search(i):
        emb_mod.embed_query_cached.cache_clear()      # include query embedding in every sample
        q, lang = queries[i % len(queries)]
        r = client.get("/api/search", params={"q": q, "lang": lang, "k": 10})
        ok(r)
        modes.add(r.json()["mode"])

    modes: set[str] = set()
    ops = {
        "evaluate_profile": lambda i: ok(client.post("/api/eligibility/evaluate",
                                                     json={"profile": eval_profiles[i % len(eval_profiles)]})),
        "explain_scheme": lambda i: ok(client.post(f"/api/eligibility/explain/{explain_cases[i % 2][0]}",
                                                   json={"profile": explain_cases[i % 2][1]})),
        "what_if": lambda i: ok(client.post("/api/eligibility/what-if", json=whatif_cases[i % 2])),
        "hybrid_search": search,
    }
    out, samples = {}, {}
    emb_mod.wait_until_loaded(600)
    for name, fn in ops.items():
        for i in range(warmup):
            fn(i)
        xs = []
        for i in range(runs):
            t0 = time.perf_counter()
            fn(i)
            xs.append((time.perf_counter() - t0) * 1000)
        samples[name] = [round(x, 2) for x in xs]
        out[name] = {"p50": pctl(xs, 0.5), "p95": pctl(xs, 0.95), "n": runs, "warmup": warmup}
    out["hybrid_search"]["modes"] = sorted(modes)
    if modes != {"hybrid"}:
        out["hybrid_search"]["note"] = "some samples ran keyword-only (embedding model not ready)"

    try:
        with httpx.Client(base_url=live_url, timeout=60) as live:
            live.get("/api/health").raise_for_status()
            for i in range(warmup):
                q, p = CHAT_QUESTIONS[i % len(CHAT_QUESTIONS)]
                chat_first_token_ms(live, q, prof(p) if p else None)
            xs = []
            for i in range(runs):
                q, p = CHAT_QUESTIONS[i % len(CHAT_QUESTIONS)]
                xs.append(chat_first_token_ms(live, q, prof(p) if p else None)[0])
        samples["chat_first_token"] = [round(x, 2) for x in xs]
        out["chat_first_token"] = {"p50": pctl(xs, 0.5), "p95": pctl(xs, 0.95), "n": runs, "warmup": warmup,
                                   "note": f"HTTP stream to {live_url}"}
    except (httpx.HTTPError, AssertionError) as exc:
        out["chat_first_token"] = {"p50": None, "p95": None, "n": 0,
                                   "reason": f"no running server at {live_url} ({type(exc).__name__})"}
    return out, samples


# ----------------------------------------------------------------------------- results.json
def set_path(d: dict, path: tuple[str, ...], value: Any) -> None:
    for k in path[:-1]:
        d = d[k]
    if path[-1] not in d:
        raise KeyError(f"{'.'.join(path)} is not in charts/results.json")
    d[path[-1]] = value


def build_results(full: dict) -> dict:
    res = copy.deepcopy(json.loads(RESULTS_TEMPLATE.read_text(encoding="utf-8")))
    for s in ("B1", "B2", "B3", "ours"):
        set_path(res, ("decision_accuracy", s), full["decision_accuracy"][s]["value"])
    for s in ("B2", "B3", "ours"):
        set_path(res, ("unsupported_claims", s), full["unsupported_claims"][s]["value"])
    fu = full["follow_up"]
    basis = fu[fu["basis_for_results_json"]]
    set_path(res, ("followup", "smart_unresolved_per_question"), basis.get("smart"))
    set_path(res, ("followup", "fixed_unresolved_per_question"), basis.get("fixed"))
    lat = full.get("latency", {})
    for op in ("evaluate_profile", "explain_scheme", "what_if", "hybrid_search", "chat_first_token"):
        for q in ("p50", "p95"):
            set_path(res, ("latency_ms", op, q), (lat.get(op) or {}).get(q))
    return res


# ---------------------------------------------------------------------------------- REPORT
def fmt(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, float) and 0 <= v <= 1:
        return f"{v:.4f} ({v:.1%})"
    return str(v)


def report(run_dir: Path, manifest: dict, full: dict, cmd_metrics: str) -> str:
    env = manifest["environment"]
    L = [f"# SchemeSense evaluation — run {run_dir.name}", "",
         f"Raw outputs: `{run_dir}`. Metrics computed {full['computed']}. Every number is computed from the files "
         "named below; **null** means it could not be computed, and the reason is given. Nothing is estimated.", "",
         "## Reproduce", "", "```powershell",
         "docker compose exec backend python -m eval.run_systems",
         f"docker compose exec backend {cmd_metrics}", "```", "",
         "## Setup recorded for this run", "",
         f"- Seed: {env.get('seed')}; Python {env.get('python')}; {env.get('platform')}",
         f"- Packages: " + ", ".join(f"{k} {v}" for k, v in env.get("packages", {}).items() if v),
         f"- Query embedding: {env.get('query_embedding', {}).get('model')} "
         f"(snapshot {env.get('query_embedding', {}).get('model_version')}, state {env.get('query_embedding', {}).get('state')})",
         f"- App LLM (used by `ours` and `B3` chat): {env.get('app_llm')}",
         f"- Baseline LLM (B2): {manifest['baseline_llm']} — temperature 0",
         f"- Fake LLM (tests only): {manifest.get('fake_llm')}",
         f"- Gold files (sha256): " + ", ".join(f"{k}={(v or 'missing')[:12]}" for k, v in manifest["gold_files"].items()),
         f"- Gold counts: {manifest['gold_counts']}",
         ""]
    gs = full.get("gold_status", {})
    unverified = {k: v for k, v in gs.get("reviewers", {}).items() if not k or "unverified" in k.lower()
                  or "draft" in k.lower()}
    if unverified:
        L += [f"> **Gold status warning.** {sum(unverified.values())} of {sum(gs['reviewers'].values())} gold rows "
              f"are marked {', '.join(repr(k) for k in unverified)} in the reviewer column. Every number that uses "
              "them is provisional until the rows are checked against the official scheme pages.", ""]
    lab = gs.get("condition_label_reviewers", {})
    lab_draft = {k: v for k, v in lab.items() if not k or "unverified" in k.lower() or "draft" in k.lower()}
    if lab_draft:
        L += [f"> **Condition-label warning.** {sum(lab_draft.values())} of {sum(lab.values())} labelled rows in "
              f"gold_condition_labels.csv are marked {', '.join(repr(k) for k in lab_draft)}. Extraction precision/"
              "recall and the rule-based subsets of section 2b (including engine accuracy) are provisional until a "
              "person confirms those labels against the official scheme pages.", ""]
    if gs.get("not_used_by_schemesense"):
        L += ["Gold facts SchemeSense's profile cannot hold (treated as unknown by ours/B1/B3; given to B2 as text), "
              "with the number of profiles that carry each:", "",
              ", ".join(f"`{k}` ({v})" for k, v in gs["not_used_by_schemesense"].items()), ""]
    if manifest.get("gold_problems"):
        L += ["Gold rows left out:", ""] + [f"- {p}" for p in manifest["gold_problems"][:30]] + [""]
    L += ["Systems: " + "; ".join(f"**{k}** {'run' if v.get('run') else v.get('reason') or 'not run'}"
                                  for k, v in manifest["systems"].items()), "",
          f"Definitions: {json.dumps(manifest['definitions'], ensure_ascii=False)}", ""]

    def section(title: str, m: dict, extra: list[str] | None = None) -> None:
        L.append(f"## {title}")
        L.append("")
        if m.get("value") is None and "reason" in m:
            L.append(f"**null** — {m['reason']}.")
        else:
            L.extend(extra or [f"Value: {fmt(m.get('value'))}"])
        L.append("")

    ex = full["extraction"]
    section("1. Condition extraction (precision / recall / F1)", ex, None if ex.get("value") is None else [
        f"Precision {fmt(ex['value']['precision'])}, recall {fmt(ex['value']['recall'])}, F1 {fmt(ex['value']['f1'])}; "
        f"n = {ex['n_conditions']} labelled conditions in {ex['value']['schemes']} fully labelled schemes, "
        f"{ex['n_missed_rows']} missed-requirement rows. Source: gold_condition_labels.csv.",
        "", "| State | Precision | Recall | F1 | correct / incorrect / missed |", "|---|---|---|---|---|"] + [
        f"| {s} | {fmt(v['precision'])} | {fmt(v['recall'])} | {fmt(v['f1'])} | {v['correct']} / {v['incorrect']} / {v['missed']} |"
        for s, v in ex["by_state"].items()] + ["", ex["note"]])

    L += ["## 2. Decision accuracy", "", "Gold: gold_profiles.csv (one row per profile × scheme). Labels: "
          "ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL.", "", "| System | Accuracy | correct / n | errors | unparsed |",
          "|---|---|---|---|---|"]
    for s in SYSTEMS:
        m = full["decision_accuracy"][s]
        L.append(f"| {s} | {fmt(m['value'])} | " + (f"{m['correct']} / {m['n']} | {m['errors']} | {m['unparsed']} |"
                                                     if m["value"] is not None else f"– | – | null: {m['reason']} |"))
    for s in SYSTEMS:
        m = full["decision_accuracy"][s]
        if m["value"] is None:
            continue
        for key, title in (("by_state", "state"), ("by_profile_type", "profile type"), ("by_language", "language")):
            L += ["", f"{s} by {title}:", "", f"| {title} | accuracy | correct / n |", "|---|---|---|"]
            L += [f"| {k} | {fmt(v['accuracy'])} | {v['correct']} / {v['n']} |" for k, v in m[key].items()]
    L.append("")
    sp = full.get("decision_split")
    if sp is not None:
        L += ["## 2b. Decision accuracy split (ours): where the errors come from", ""]
        if "end_to_end" not in sp:
            L += [f"**null** — {sp['reason']}.", ""]
        else:
            L += ["End-to-end accuracy (above) is what a user gets. The rows below split it by subsets fixed by the "
                  "gold files, never by whether a row was decided correctly.", "",
                  "| Subset | Accuracy | correct / n | share of rows |", "|---|---|---|---|"]
            for key, title in (("end_to_end", "All rows (end to end)"),
                               ("profile_expressible", "Profile fully expressible in SchemeSense"),
                               ("profile_has_extra_facts", "Profile has facts SchemeSense cannot hold"),
                               ("rules_verified_correct", "Scheme rules labelled all correct by a person"),
                               ("rules_with_labelled_error", "Scheme rules with a labelled error"),
                               ("rules_not_labelled", "Scheme rules not (fully) labelled"),
                               ("engine_accuracy", "**Engine accuracy**: verified rules + expressible profile")):
                m = sp[key]
                L.append(f"| {title} | {fmt(m['value'])} | " + (
                    f"{m['correct']} / {m['n']} | {fmt(m['share_of_rows'])} |" if m["value"] is not None
                    else f"– / 0 | null: {m['reason']} |"))
            L += ["", f"Schemes by rule verdict: {sp['schemes_by_rule_verdict']}.", "", sp["definition"], ""]
    fa = full["explanation_faithfulness"]
    section("3. Explanation faithfulness (ours)", fa, None if fa.get("value") is None else [
        f"{fmt(fa['value'])}: {fa['faithful']} of {fa['n']} explanations. {fa['definition']}."])

    rt = full["retrieval"]
    section("4. Retrieval recall@k per language (ours, GET /api/search)", rt, None if rt.get("value") is None else [
        "| Language | n | scheme recall@5 | scheme recall@10 | section recall@5 | section recall@10 | mode |",
        "|---|---|---|---|---|---|---|"] + [
        f"| {lang} | {v['n']} | {fmt(v['scheme_recall@5'])} | {fmt(v['scheme_recall@10'])} | "
        f"{fmt(v['section_recall@5'])} | {fmt(v['section_recall@10'])} | {', '.join(v['modes'])} |"
        for lang, v in rt["value"].items()] + ["", rt["definition"] + "."])

    L += ["## 5. Unsupported claims and citation coverage (human-labelled)", "",
          f"Claims exported: {full['claims_export']}.", "", "| System | Unsupported rate | n labelled | Citation coverage |",
          "|---|---|---|---|"]
    for s in ("ours", "B2", "B3"):
        u = full["unsupported_claims"][s]
        c = full["citation_coverage"].get(s, {"value": None, "reason": "B2 gives no citations"})
        L.append(f"| {s} | {fmt(u['value']) if u['value'] is not None else 'null: ' + u['reason']} | {u.get('n', '–')} | "
                 f"{fmt(c['value']) if c['value'] is not None else 'null: ' + c.get('reason', '')} |")
    L += ["", "Unsupported = label_supported 'no' / labelled claims ('partly' reported separately in metrics_full.json). "
          "Citation coverage = claims whose cited passage supports them (label_citation_supports 'yes') / labelled claims.", ""]
    ns = full["not_in_source"]
    section("6. 'Not in the source' on unanswerable questions (ours)", ns, None if ns.get("value") is None else [
        f"{fmt(ns['value'])}: {ns['correct']} of {ns['n']}."])

    fu = full["follow_up"]
    L += ["## 7. Follow-up efficiency (smart vs fixed order)", "",
          f"results.json uses the **{fu['basis_for_results_json']}** profiles. {fu['synthetic']['definition']}. "
          "Fixed order = the profile form order (app.vocab.PROFILE_FIELDS).", ""]
    for basis in ("synthetic", "gold"):
        m = fu[basis]
        if m.get("value", 0) is None:
            L += [f"{basis}: **null** — {m['reason']}.", ""]
            continue
        L += [f"{basis} ({m['n_profiles']} profiles):", "", "| after q questions | 0 | 3 | 5 | 10 | 15 | 20 | last |",
              "|---|---|---|---|---|---|---|---|"]
        for k in ("smart", "fixed"):
            c = m[k]
            L.append(f"| {k} unresolved (mean) | " + " | ".join(str(c[i]) if i < len(c) else "–"
                                                               for i in (0, 3, 5, 10, 15, 20)) + f" | {c[-1]} |")
        L += ["", "| profile | smart questions until done | questionnaire length | final unresolved | same end state |",
              "|---|---|---|---|---|"]
        L += [f"| {p['profile']} | {p['questions_smart_until_done']} | {p['questionnaire_length']} | "
              f"{p['final_unresolved']} | {p['smart_final_equals_fixed_final']} |" for p in m["profiles"]]
        L.append("")

    ck = full["checklist_merge_checks"]
    L += ["## 8. Checklist", "", f"Merge checks (no gold needed): {ck['sets_passed']} of {ck['n_sets']} random sets of "
          f"{ck['schemes_per_set']} schemes passed (seed {ck['seed']}). Checks: {ck['checks']}."]
    if ck["failures"]:
        L += ["", "Failures: " + json.dumps(ck["failures"][:3], ensure_ascii=False)]
    cp = full["checklist_pr"]
    L += ["", "Precision / recall against gold_checklists.csv: " + (
        f"**null** — {cp['reason']}." if cp.get("value") is None else
        f"precision {fmt(cp['value']['precision'])}, recall {fmt(cp['value']['recall'])} over {cp['schemes']} schemes "
        f"({cp['counts']})."), ""]

    L += ["## 9. Latency (in-process requests; chat over HTTP to the running server)", ""]
    lat = full.get("latency")
    if not lat:
        L += ["**null** — skipped with --skip-latency.", ""]
    else:
        L += ["| Operation | p50 ms | p95 ms | n (after warm-up) | warm-up | note |", "|---|---|---|---|---|---|"]
        for op, v in lat.items():
            L.append(f"| {op} | {fmt(v.get('p50'))} | {fmt(v.get('p95'))} | {v.get('n')} | {v.get('warmup', '–')} | "
                     f"{v.get('reason') or v.get('note') or ''} |")
        L.append("")
        L.append("Samples: latency_samples.json. Docker Desktop on Windows shows large run-to-run variance (docs/decisions.md ADR-009).")
    L += ["", "## Not measured here", "",
          "- Translation quality: human ratings in eval/translation_validation/ (separate sheets).",
          "- Comparison with the live myScheme portal: by hand, not automated.", ""]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", type=Path, help="run folder (default: the latest in eval/runs)")
    ap.add_argument("--latency-runs", type=int, default=200)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--skip-latency", action="store_true")
    ap.add_argument("--live-url", default="http://localhost:8000")
    args = ap.parse_args(argv)
    random.seed(SEED)

    if not RESULTS_TEMPLATE.is_file():
        print(f"{RESULTS_TEMPLATE} is missing; it defines the results.json format.")
        return 2
    run_dir = args.run or latest_run_dir()
    if run_dir is None or not (run_dir / "manifest.json").is_file():
        print("No run folder with a manifest.json. Run `python -m eval.run_systems` first.")
        return 2
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    decs, qs = read_jsonl(run_dir / "decisions.jsonl"), read_jsonl(run_dir / "questions.jsonl")

    from fastapi.testclient import TestClient

    from app.db import get_engine
    from app.eligibility.service import get_eligibility_engine
    from app.main import app

    full: dict[str, Any] = {"computed": datetime.now().isoformat(timespec="seconds"), "run": run_dir.name,
                            "environment_at_metrics": environment()}
    full["gold_status"] = {
        "reviewers": dict(Counter(r.get("reviewer") or "" for r in decs + qs)),
        "not_used_by_schemesense": dict(Counter(re.sub(r"=.*? \(", " (", x).split(" (")[0]
                                                for d in decs for x in d.get("not_used_by_schemesense", []))
                                        .most_common()),
    }
    try:
        load_condition_labels(), load_profiles(), load_checklist_labels()
    except GoldError as exc:
        print(f"gold file problem: {exc}")
        return 2
    # Condition labels feed extraction P/R/F1 and the 2b split; count only rows that carry a label.
    full["gold_status"]["condition_label_reviewers"] = dict(Counter(
        r.get("reviewer") or "" for r in load_condition_labels()[0]
        if r.get("gold_is_correct_yes_no") or r.get("missing_condition_text")))
    with TestClient(app) as client, get_engine().connect() as conn:
        print("extraction, decisions, retrieval, claims ...")
        full["extraction"] = extraction(conn)
        full["decision_accuracy"], full["explanation_faithfulness"] = decisions(decs, manifest)
        gp_ids = sorted({d["scheme_id"] for d in decs})
        scheme_conditions: dict[str, set[str]] = {s: set() for s in gp_ids}
        for sid, cid in conn.execute(text("SELECT scheme_id, condition_id FROM schemesense.scheme_conditions "
                                          "WHERE scheme_id = ANY(:i)"), {"i": gp_ids}).all():
            scheme_conditions[sid].add(cid)
        full["decision_split"] = decision_split(decs, load_condition_labels()[0], scheme_conditions)
        full["retrieval"] = retrieval(qs)
        full["unsupported_claims"], full["citation_coverage"], full["claims_export"] = claims(run_dir, qs, manifest)
        full["not_in_source"] = not_in_source(qs)
        print("follow-up efficiency ...")
        full["follow_up"] = follow_up_section(get_eligibility_engine())
        print("checklist checks ...")
        full["checklist_merge_checks"] = checklist_checks(client, conn)
        full["checklist_pr"] = checklist_pr(client)
        if not args.skip_latency:
            print(f"latency ({args.warmup} warm-up + {args.latency_runs} runs per operation) ...")
            full["latency"], samples = latency(client, args.latency_runs, args.warmup, args.live_url)
            write_new(run_dir / "latency_samples.json", json.dumps(samples))

    results = build_results(full)
    cmd = f"python -m eval.metrics --run {run_dir.as_posix()}" + (" --skip-latency" if args.skip_latency else "")
    write_new(run_dir / "results.json", json.dumps(results, ensure_ascii=False, indent=2))
    write_new(run_dir / "metrics_full.json", json.dumps(full, ensure_ascii=False, indent=2, default=str))
    write_new(run_dir / "REPORT.md", report(run_dir, manifest, full, cmd))
    print(f"\nWrote results.json, metrics_full.json and REPORT.md in {run_dir}")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
