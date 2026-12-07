"""Phase 4 scenarios (CLAUDE.md section 4):
  4. What-if substitutes a value, re-evaluates and shows the disclaimer.
  5. Follow-up picks the attribute that resolves the most uncertainty.

Every expected number is recomputed here by a full, independent engine re-run, never typed in.
"""

from collections import Counter
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.eligibility import FollowUpResponse, SuggestionsResponse, WhatIfResponse
from app.eligibility import EligibilityEngine, EligibilityStatus, load_rulebook
from app.eligibility.questions import allowed_values
from app.main import app
from app.vocab import FIXED_ATTRIBUTES, PROFILE_FIELDS
from tests.scenario_profiles import TN_STUDENT, TN_STUDENT_HIGH_INCOME, TN_STUDENT_NO_INCOME

# CLAUDE.md rule 8, verbatim (deliberately not imported from app code).
WHAT_IF_DISCLAIMER = ("What-if results are informational only. They show how the scheme rules work and are not "
                      "advice to change or misstate any fact about yourself.")

PM_USP = "62f086cf0d19ad9bf55aaf8a"                 # annual_family_income <= 4,50,000 INR
PM_USP_INCOME = "62f086cf0d19ad9bf55aaf8a-c004"
NOT_ELIGIBLE = "NOT_ELIGIBLE"
LIKELY = {"ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED"}


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def engine(db_engine) -> EligibilityEngine:
    return EligibilityEngine(load_rulebook(db_engine))


def _profile(p) -> dict[str, Any]:
    return p.model_dump(exclude_none=True, mode="json")


def post_what_if(client, profile, changes) -> dict:
    r = client.post("/api/eligibility/what-if", json={"profile": _profile(profile), "changes": changes})
    assert r.status_code == 200, r.text
    WhatIfResponse.model_validate(r.json())
    return r.json()


def post_suggestions(client, profile) -> dict:
    r = client.post("/api/eligibility/what-if/suggestions", json={"profile": _profile(profile)})
    assert r.status_code == 200, r.text
    SuggestionsResponse.model_validate(r.json())
    return r.json()


def post_follow_up(client, profile, skipped=()) -> dict:
    r = client.post("/api/eligibility/follow-up", json={"profile": _profile(profile), "skipped": list(skipped)})
    assert r.status_code == 200, r.text
    FollowUpResponse.model_validate(r.json())
    return r.json()


def full_rerun(engine, profile, changes) -> set[tuple[str, str, str]]:
    """Independent oracle: evaluate both profiles over the base scheme set, compare every status."""
    p = profile.to_engine_dict()
    base = engine.evaluate_all(p)
    p2 = {**p, **{k: v for k, v in changes.items() if v is not None}}
    for k, v in changes.items():
        if v is None:
            p2.pop(k, None)
    new = engine.evaluate_all(p2, list(base), restrict_to_state=False)
    return {(k, base[k].status.value, new[k].status.value) for k in base if base[k].status != new[k].status}


# ====================================================================== scenario 4: what-if
def test_scenario4_income_what_if_flips_scheme_and_condition(client, engine):
    data = post_what_if(client, TN_STUDENT_HIGH_INCOME, {"annual_family_income": 450000})

    assert data["disclaimer"] == WHAT_IF_DISCLAIMER
    [chg] = data["changes_applied"]
    assert chg == {**chg, "attribute": "annual_family_income", "from": 1200000, "to": 450000,
                   "from_text": "₹12,00,000", "to_text": "₹4,50,000", "is_fixed_attribute": False}

    # substitute + re-evaluate: identical to an independent full re-run
    got = {(c["scheme_id"], c["before"], c["after"]) for c in data["scheme_changes"]}
    assert got == full_rerun(engine, TN_STUDENT_HIGH_INCOME, {"annual_family_income": 450000})
    assert got, "the income change should move at least one scheme"

    # the anchor scheme: before NOT_ELIGIBLE, after not; its income condition flipped FAIL -> PASS
    pm = next(c for c in data["scheme_changes"] if c["scheme_id"] == PM_USP)
    assert pm["before"] == NOT_ELIGIBLE and pm["after"] != NOT_ELIGIBLE
    assert pm["after"] == engine.evaluate(PM_USP, TN_STUDENT_HIGH_INCOME.model_copy(
        update={"annual_family_income": 450000})).status.value
    flip = next(f for f in pm["flipped_conditions"] if f["condition_id"] == PM_USP_INCOME)
    assert (flip["before"], flip["after"]) == ("FAIL", "PASS")
    assert "₹4,50,000" in flip["line"] and flip["original_source_sentence"]
    # only conditions on the changed attribute can flip
    assert all(f["attribute"] == "annual_family_income"
               for c in data["scheme_changes"] for f in c["flipped_conditions"])

    s = data["summary"]
    assert s["schemes_changed"] == len(got)
    assert s["no_longer_failing"] == sum(b == NOT_ELIGIBLE and a != NOT_ELIGIBLE for _, b, a in got)
    assert s["no_longer_failing"] == s["to_likely"] + s["to_possibly"]


def test_scenario4_fixed_attribute_is_flagged_and_multi_change(client, engine):
    changes = {"age": 65, "annual_family_income": 72000}
    data = post_what_if(client, TN_STUDENT_HIGH_INCOME, changes)
    flags = {c["attribute"]: c["is_fixed_attribute"] for c in data["changes_applied"]}
    assert flags == {"age": True, "annual_family_income": False}
    assert data["disclaimer"] == WHAT_IF_DISCLAIMER
    got = {(c["scheme_id"], c["before"], c["after"]) for c in data["scheme_changes"]}
    assert got == full_rerun(engine, TN_STUDENT_HIGH_INCOME, changes)


def test_scenario4_removing_a_value_never_creates_a_pass(client, engine):
    """Making income unknown can only make schemes 'possibly eligible' (missing is UNKNOWN, never PASS)."""
    data = post_what_if(client, TN_STUDENT, {"annual_family_income": None})
    assert data["scheme_changes"], "removing income should affect some scheme"
    assert {c["after"] for c in data["scheme_changes"]} == {"POSSIBLY_ELIGIBLE"}
    for c in data["scheme_changes"]:
        for f in c["flipped_conditions"]:
            assert f["after"] == "UNKNOWN"
    got = {(c["scheme_id"], c["before"], c["after"]) for c in data["scheme_changes"]}
    assert got == full_rerun(engine, TN_STUDENT, {"annual_family_income": None})


@pytest.mark.parametrize("changes", [
    {},                                        # nothing to simulate
    {"favourite_colour": "blue"},              # not a profile attribute
    {"declarations": {"x": True}},             # not a structured attribute
    {"gender": "robot"},                       # outside the vocabulary
    {"education_level": "bachelor"},           # off the ordinal scale
    {"occupation": "farmer"},                  # list attribute given as a scalar
])
def test_scenario4_invalid_changes_rejected(client, changes):
    r = client.post("/api/eligibility/what-if", json={"profile": _profile(TN_STUDENT), "changes": changes})
    assert r.status_code == 422, r.text


def test_scenario4_suggestions_are_engine_reruns(client, engine):
    data = post_suggestions(client, TN_STUDENT_HIGH_INCOME)
    assert data["disclaimer"] == WHAT_IF_DISCLAIMER
    assert data["changeable"], "a high-income student should get income suggestions"
    assert data["fixed"], "age thresholds should be listed as fixed"

    for kind, fixed in (("changeable", False), ("fixed", True)):
        rows = data[kind]
        assert len(rows) <= 8
        counts = [(r["schemes_no_longer_failing"], r["to_likely"]) for r in rows]
        assert counts == sorted(counts, reverse=True), f"{kind} not ranked by schemes moved"
        for r in rows:
            assert r["is_fixed_attribute"] is fixed
            assert (r["attribute"] in FIXED_ATTRIBUTES) is fixed
            assert (r["note"] is not None) is fixed
            assert r["schemes_no_longer_failing"] > 0
            assert r["value_text"] in r["sentence"]
            # re-run independently: the reported numbers are real
            rerun = full_rerun(engine, TN_STUDENT_HIGH_INCOME, {r["attribute"]: r["value"]})
            moved = {sid for sid, b, a in rerun if b == NOT_ELIGIBLE and a != NOT_ELIGIBLE}
            assert r["schemes_no_longer_failing"] == len(moved)
            assert set(r["scheme_ids"]) == moved
            assert r["to_likely"] == sum(a in LIKELY for sid, b, a in rerun if sid in moved)
            assert r["newly_failing"] == sum(a == NOT_ELIGIBLE and b != NOT_ELIGIBLE for _, b, a in rerun)

    income = [r for r in data["changeable"] if r["attribute"] == "annual_family_income"]
    assert income and all(r["direction"] == "at_most" for r in income)
    # ladder: a lower income limit is listed only if it moves more schemes than every higher one
    by_value = sorted(income, key=lambda r: -r["value"])
    assert [r["schemes_no_longer_failing"] for r in by_value] == sorted(
        r["schemes_no_longer_failing"] for r in by_value)
    assert len({r["schemes_no_longer_failing"] for r in by_value}) == len(by_value)
    top = data["changeable"][0]
    assert top["sentence"].startswith("If ") and "would no longer fail" in top["sentence"]


def test_scenario4_suggestions_cover_the_anchor_scheme(client, engine):
    """PM-USP fails only on income <= 4,50,000: some income suggestion must move it."""
    data = post_suggestions(client, TN_STUDENT_HIGH_INCOME)
    assert any(PM_USP in r["scheme_ids"] for r in data["changeable"] if r["attribute"] == "annual_family_income")


def test_scenario4_no_suggestions_when_nothing_fails(client):
    from app.eligibility import Profile
    data = post_suggestions(client, Profile(state="Tamil Nadu"))
    assert data["changeable"] == [] and data["fixed"] == []
    assert data["disclaimer"] == WHAT_IF_DISCLAIMER


# ===================================================================== scenario 5: follow-up
def independent_unknown_counts(engine, profile) -> Counter:
    """Count, per structured attribute, the POSSIBLY_ELIGIBLE schemes where it is a mandatory UNKNOWN."""
    cnt: Counter = Counter()
    for r in engine.evaluate_all(profile).values():
        if r.status != EligibilityStatus.POSSIBLY_ELIGIBLE:
            continue
        attrs = set()
        for t in r.trace:
            if t.is_mandatory and t.result == "UNKNOWN" and t.evaluation_mode == "profile_attribute":
                attrs.add(t.attribute)
        cnt.update(attrs)
    return cnt


def test_scenario5_follow_up_asks_the_most_resolving_attribute(client, engine):
    data = post_follow_up(client, TN_STUDENT_NO_INCOME)
    q = data["question"]
    assert q is not None and data["done"] is False

    cnt = independent_unknown_counts(engine, TN_STUDENT_NO_INCOME)
    present = set(TN_STUDENT_NO_INCOME.to_engine_dict())
    eligible = {a: n for a, n in cnt.items() if a in PROFILE_FIELDS and a not in present}
    best = max(eligible.values())
    assert q["resolves_count"] == best
    assert eligible[q["attribute"]] == best
    assert q["attribute"] == "annual_family_income"   # the one value removed from the scenario-1 profile
    assert q["input_type"] == "number" and q["unit"] == "INR" and q["allowed_values"] == []
    assert q["question_text"] and q["label"] == "Annual family income" and q["is_sensitive"] is True

    ranked = data["ranking"]
    assert ranked[0]["attribute"] == q["attribute"]
    assert [r["count"] for r in ranked] == sorted((r["count"] for r in ranked), reverse=True)
    for r in ranked:
        assert r["count"] == eligible[r["attribute"]]
    assert data["possibly_eligible_count"] == sum(
        r.status == EligibilityStatus.POSSIBLY_ELIGIBLE for r in engine.evaluate_all(TN_STUDENT_NO_INCOME).values())


def test_scenario5_answering_removes_the_question_and_resolves_schemes(client, engine):
    first = post_follow_up(client, TN_STUDENT_NO_INCOME)
    attr = first["question"]["attribute"]
    answered = TN_STUDENT_NO_INCOME.model_copy(update={attr: TN_STUDENT.annual_family_income})
    second = post_follow_up(client, answered)
    assert all(r["attribute"] != attr for r in second["ranking"])
    assert second["question"] is None or second["question"]["attribute"] != attr
    # more information never re-opens a decided scheme: the open set can only shrink
    assert second["possibly_eligible_count"] <= first["possibly_eligible_count"]
    # and no still-open scheme is waiting on the answered attribute
    assert independent_unknown_counts(engine, answered)[attr] == 0


def test_scenario5_skipped_and_present_attributes_are_not_asked(client):
    first = post_follow_up(client, TN_STUDENT_NO_INCOME)
    skip = first["question"]["attribute"]
    data = post_follow_up(client, TN_STUDENT_NO_INCOME, skipped=[skip])
    assert data["question"]["attribute"] != skip
    assert all(r["attribute"] != skip for r in data["ranking"])
    present = set(TN_STUDENT_NO_INCOME.to_engine_dict())
    assert not present & {r["attribute"] for r in data["ranking"]}


def test_scenario5_self_declarations_never_asked(client, engine):
    data = post_follow_up(client, TN_STUDENT_NO_INCOME)
    for r in data["ranking"]:
        assert r["attribute"] in PROFILE_FIELDS
    # a scheme whose only unknowns are self-declarations contributes nothing
    for r in engine.evaluate_all(TN_STUDENT_NO_INCOME).values():
        if r.status == EligibilityStatus.POSSIBLY_ELIGIBLE and r.unknown and all(
                t.evaluation_mode == "self_declaration" for t in r.unknown):
            break
    else:
        pytest.fail("expected at least one scheme left open only by self-declarations")


def test_scenario5_enum_question_offers_vocabulary_values(client):
    """With income and most details known, an enum/boolean question carries its allowed values."""
    from app.eligibility import Profile
    data = post_follow_up(client, Profile(state="Tamil Nadu", age=30, annual_family_income=100000))
    q = data["question"]
    assert q is not None
    if q["input_type"] in ("enum", "enum_list"):
        assert [v["value"] for v in q["allowed_values"]] == list(allowed_values(q["attribute"]))
    elif q["input_type"] == "boolean":
        assert q["allowed_values"] == []


def test_follow_up_rejects_unknown_skipped_attribute(client):
    r = client.post("/api/eligibility/follow-up",
                    json={"profile": _profile(TN_STUDENT), "skipped": ["shoe_size"]})
    assert r.status_code == 422
