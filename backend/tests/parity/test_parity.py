"""PARITY: the production engine (Postgres) must reproduce reference/engine.py (CSVs) exactly.

For every profile and every evaluated scheme: same scheme set, status, logic result, reason,
no-rules flag, failed/unknown lists, and for every condition in the trace (in order) the same
result, note, user value and rule metadata. Runs 500+ seeded random profiles plus the fixed
scenario profiles and raw edge-case dicts. Fails with a readable diff.

Size can be raised (never lowered below 500) with PARITY_PROFILES=<n>; seed with PARITY_SEED.
"""

import json
import os
import time
from typing import Any

import pytest

from app.eligibility import SchemeResult
from tests.parity.profiles import ProfileGenerator
from tests.scenario_profiles import RAW_EDGE_PROFILES, SCENARIO_PROFILES

N_RANDOM = max(500, int(os.environ.get("PARITY_PROFILES", "520")))
SEED = int(os.environ.get("PARITY_SEED", "20261118"))
MAX_REPORTED = 40

# reference trace key -> port ConditionResult field
TRACE_FIELDS = {
    "condition_id": "condition_id", "group_id": "group_id", "attribute": "attribute", "operator": "operator",
    "requirement": "requirement", "unit": "unit", "user_value": "user_value", "result": "result", "note": "note",
    "is_mandatory": "is_mandatory", "is_exclusion": "is_exclusion", "evaluation_mode": "evaluation_mode",
    "source_sentence": "original_source_sentence", "source_section_id": "source_section_id",
    "confidence": "extraction_confidence", "verification_status": "verification_status",
}


def _norm(key: str, v: Any) -> Any:
    # CSV has '' where Postgres has NULL (reference keeps '' for source_section_id).
    if key == "source_section_id" and v == "":
        return None
    return v


def _same(a: Any, b: Any) -> bool:
    return a == b and (a is None) == (b is None)


def compare_scheme(ref: dict, new: SchemeResult) -> list[str]:
    diffs: list[str] = []

    def check(name: str, a: Any, b: Any) -> None:
        if not _same(a, b):
            diffs.append(f"{name}: reference={a!r} port={b!r}")

    check("status", ref["status"], new.status)
    check("reason", ref.get("reason"), new.reason)
    check("logic_result", ref.get("logic_result"), new.logic_result)
    check("no_rules_extracted", ref.get("no_rules_extracted"), new.no_rules_extracted)
    if "verification_status" in ref:
        check("verification_status", ref["verification_status"], new.verification_status)
    if "scheme_name" in ref:
        check("scheme_name", ref["scheme_name"], new.scheme_name)
    check("failed ids", [t["condition_id"] for t in ref.get("failed", [])], [c.condition_id for c in new.failed])
    check("unknown ids", [t["condition_id"] for t in ref.get("unknown", [])], [c.condition_id for c in new.unknown])
    rt, nt = ref["trace"], new.trace
    check("trace length", len(rt), len(nt))
    for i, (r, n) in enumerate(zip(rt, nt)):
        for rk, nk in TRACE_FIELDS.items():
            a, b = _norm(rk, r[rk]), getattr(n, nk)
            if not _same(a, b):
                diffs.append(f"trace[{i}] {r['condition_id']}.{nk}: reference={a!r} port={b!r}")
    return diffs


def compare_profile(label: str, profile: dict, ref_engine, port_engine) -> tuple[list[str], dict]:
    ref_all = ref_engine.evaluate_all(profile)
    new_all = port_engine.evaluate_all(profile)
    out: list[str] = []
    missing, extra = set(ref_all) - set(new_all), set(new_all) - set(ref_all)
    if missing or extra:
        out.append(f"[{label}] scheme set differs: only in reference={sorted(missing)[:5]} "
                   f"only in port={sorted(extra)[:5]}")
    for sid in ref_all.keys() & new_all.keys():
        for d in compare_scheme(ref_all[sid], new_all[sid]):
            out.append(f"[{label}] scheme {sid} ({new_all[sid].scheme_name[:50]}): {d}")
    return out, new_all


def _run(cases: list[tuple[str, dict]], reference_engine, port_engine) -> None:
    failures: list[str] = []
    failing_profiles: dict[str, dict] = {}
    schemes_checked = conditions_checked = 0
    t0 = time.perf_counter()
    for label, profile in cases:
        diffs, res = compare_profile(label, profile, reference_engine, port_engine)
        if diffs:
            failing_profiles[label] = profile
            failures.extend(diffs)
        schemes_checked += len(res)
        conditions_checked += sum(len(r.trace) for r in res.values())
    print(f"\nparity: {len(cases)} profiles, {schemes_checked} scheme results, "
          f"{conditions_checked} condition results compared in {time.perf_counter() - t0:.1f}s; "
          f"{len(failing_profiles)} profiles differ")
    if failures:
        first = next(iter(failing_profiles))
        report = "\n".join(failures[:MAX_REPORTED])
        more = f"\n... and {len(failures) - MAX_REPORTED} more" if len(failures) > MAX_REPORTED else ""
        pytest.fail(
            f"Engine differs from reference/engine.py in {len(failing_profiles)} profile(s), "
            f"{len(failures)} difference(s):\n{report}{more}\n\n"
            f"First failing profile [{first}]:\n{json.dumps(failing_profiles[first], indent=1, default=str)}",
            pytrace=False,
        )


def test_parity_scenario_profiles(reference_engine, port_engine):
    cases = [(name, p.to_engine_dict()) for name, p in SCENARIO_PROFILES.items()]
    _run(cases, reference_engine, port_engine)


def test_parity_raw_edge_profiles(reference_engine, port_engine):
    _run(list(RAW_EDGE_PROFILES.items()), reference_engine, port_engine)


def test_parity_random_profiles(reference_engine, port_engine):
    gen = ProfileGenerator(port_engine.rb, seed=SEED)
    profiles = gen.profiles(N_RANDOM)
    assert len(profiles) >= 500
    _run([(f"random#{i} seed={SEED}", p) for i, p in enumerate(profiles)], reference_engine, port_engine)


def test_parity_restrict_to_state_off(reference_engine, port_engine):
    """restrict_to_state is a profile key in the reference and a parameter in the port."""
    p = SCENARIO_PROFILES["tn_student"].to_engine_dict()
    ref = reference_engine.evaluate_all({**p, "restrict_to_state": False})
    new = port_engine.evaluate_all(p, restrict_to_state=False)
    assert set(ref) == set(new) and len(new) == 3534
    diffs = [d for sid in ref for d in compare_scheme(ref[sid], new[sid])]
    assert not diffs, "\n".join(diffs[:MAX_REPORTED])


def test_parity_covers_every_outcome(port_engine):
    """The random set must actually exercise all statuses and all condition results."""
    gen = ProfileGenerator(port_engine.rb, seed=SEED)
    statuses, results, notes = set(), set(), set()
    for p in gen.profiles(60):
        for r in port_engine.evaluate_all(p).values():
            statuses.add(r.status.value)
            for c in r.trace:
                results.add(c.result.value)
                notes.add((c.note or "").split(":")[0].split("'")[0])
    assert statuses == {"LIKELY_ELIGIBLE_VERIFICATION_REQUIRED", "POSSIBLY_ELIGIBLE", "NOT_ELIGIBLE", "NOT_APPLICABLE"}
    assert results == {"PASS", "FAIL", "UNKNOWN"}
    for expected in ("ordinal comparison", "self-declared", "self-declaration not answered", "unit ",
                     "profile has no value for "):
        assert expected in notes, (expected, notes)


def test_comparator_detects_differences(reference_engine, port_engine):
    """Mutation check: the diff must catch a changed status, condition result, note or order."""
    import copy

    p = SCENARIO_PROFILES["tn_student"].to_engine_dict()
    sid = next(s for s, r in port_engine.evaluate_all(p).items() if len(r.trace) >= 2)
    ref, new = reference_engine.evaluate(sid, p), port_engine.evaluate(sid, p)
    assert compare_scheme(ref, new) == []

    mutations = {
        "status": lambda r: r.update(status="ELIGIBLE"),
        "result": lambda r: r["trace"][0].update(result="PASS" if r["trace"][0]["result"] != "PASS" else "FAIL"),
        "note": lambda r: r["trace"][0].update(note="something else"),
        "order": lambda r: r["trace"].reverse(),
        "unknown list": lambda r: r["unknown"].append(r["trace"][0]),
    }
    for name, mutate in mutations.items():
        m = copy.deepcopy(ref)
        mutate(m)
        assert compare_scheme(m, new), f"comparator missed a {name} change"
