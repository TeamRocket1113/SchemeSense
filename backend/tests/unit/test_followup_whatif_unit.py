"""Phase 4 unit tests on synthetic rulebooks (no database)."""

from app.eligibility import EligibilityEngine, Profile
from app.eligibility import followup, whatif
from app.eligibility.questions import allowed_values, question
from app.vocab import EDU_RANK, PROFILE_FIELDS
from tests.unit.rulebook_factory import cond, group, rulebook, scheme


def _engine(spec):
    """spec: list of (scheme_id, [conditions...]) each under one AND root."""
    schemes, groups, conds = [], [], []
    for sid, cs in spec:
        schemes.append(scheme(sid))
        groups.append(group(f"{sid}-g001", scheme=sid))
        for i, (attr, op, val, kw) in enumerate(cs, 1):
            conds.append(cond(f"{sid}-c{i:03d}", attr, op, val, group=f"{sid}-g001", scheme=sid, **kw))
    return EligibilityEngine(rulebook(schemes, groups, conds))


def test_profile_fields_are_profile_attributes():
    assert set(PROFILE_FIELDS) <= set(Profile.model_fields)
    structured = set(Profile.model_fields) - {"applicant_type", "include_non_individual", "declarations"}
    assert structured == set(PROFILE_FIELDS)


def test_question_allowed_values_follow_the_vocabulary():
    q = question("education_level")
    assert [v["value"] for v in q["allowed_values"]] == list(EDU_RANK)
    assert question("occupation")["is_list"] is True
    assert question("age")["is_fixed"] is True and question("age")["allowed_values"] == []
    assert "farmer" in allowed_values("occupation")


def test_follow_up_tie_prefers_boolean_over_number_then_name():
    # two schemes; each unknown on income (number) and bpl (boolean) and disability (boolean)
    e = _engine([(s, [("annual_family_income", "less_than_or_equal", 100000, {"value_type": "number", "unit": "INR"}),
                      ("bpl_status", "equals", True, {"value_type": "boolean"}),
                      ("disability", "equals", False, {"value_type": "boolean"})]) for s in ("S1", "S2")])
    out = followup.follow_up(e, {})
    assert [r["attribute"] for r in out["ranking"]] == ["bpl_status", "disability", "annual_family_income"]
    assert out["question"]["attribute"] == "bpl_status" and out["question"]["resolves_count"] == 2


def test_follow_up_count_beats_cost_and_ignores_self_declarations():
    e = _engine([
        ("S1", [("age", "greater_than_or_equal", 18, {"value_type": "number", "unit": "years"}),
                ("other_special_conditions", "equals", True, {"mode": "self_declaration", "value_type": "text"})]),
        ("S2", [("age", "greater_than_or_equal", 18, {"value_type": "number", "unit": "years"}),
                ("bpl_status", "equals", True, {"value_type": "boolean"})]),
    ])
    out = followup.follow_up(e, {})
    assert out["question"]["attribute"] == "age" and out["question"]["resolves_count"] == 2
    assert "other_special_conditions" not in {r["attribute"] for r in out["ranking"]}
    # answered or skipped attributes drop out; nothing left -> done
    assert followup.follow_up(e, {"age": 30}, skipped={"bpl_status"})["done"] is True


def test_follow_up_only_counts_possibly_eligible_schemes():
    e = _engine([("S1", [("age", "less_than", 18, {"value_type": "number", "unit": "years"}),
                         ("bpl_status", "equals", True, {"value_type": "boolean"})])])
    # age 30 fails -> NOT_ELIGIBLE: its unknown bpl_status is not worth asking
    assert followup.follow_up(e, {"age": 30})["done"] is True


def test_suggestion_candidates_use_reference_thresholds():
    e = _engine([
        ("S1", [("annual_family_income", "less_than_or_equal", 250000, {"value_type": "number", "unit": "INR"})]),
        ("S2", [("annual_family_income", "less_than", 100000, {"value_type": "number", "unit": "INR"})]),
        ("S3", [("marks_percentage", "greater_than_or_equal", 60, {"value_type": "number", "unit": "percent"})]),
        ("S4", [("land_holding_area", "less_than_or_equal", 5, {"value_type": "number", "unit": "acre"})]),
        ("S5", [("land_holding_area", "less_than_or_equal", 5, {"value_type": "number", "unit": "bigha"})]),
        ("S6", [("education_level", "greater_than_or_equal", "undergraduate", {"value_type": "ordinal"})]),
        ("S7", [("age", "between", [18, 40], {"value_type": "number_range", "unit": "years"})]),
    ])
    p = {"annual_family_income": 900000, "marks_percentage": 40, "land_holding_area": 10,
         "education_level": "class_10", "age": 50}
    cands = set(whatif.suggestion_candidates(e.evaluate_all(p)))
    assert cands == {
        ("annual_family_income", 250000, "at_most"),
        ("annual_family_income", 99999, "at_most"),          # less_than -> limit - 1
        ("marks_percentage", 60, "at_least"),
        ("land_holding_area", 5 * 0.404686, "at_most"),      # acre limit in profile hectares
        ("education_level", "undergraduate", "at_least"),
    }                                                        # bigha and between: no candidate


def test_suggestions_ladder_drops_dominated_values():
    e = _engine([
        ("S1", [("annual_family_income", "less_than_or_equal", 250000, {"value_type": "number", "unit": "INR"})]),
        ("S2", [("annual_family_income", "less_than_or_equal", 100000, {"value_type": "number", "unit": "INR"}),
                ("disability", "equals", True, {"value_type": "boolean"})]),
        ("S3", [("annual_family_income", "less_than_or_equal", 50000, {"value_type": "number", "unit": "INR"}),
                ("bpl_status", "equals", True, {"value_type": "boolean"})]),
    ])
    p = {"annual_family_income": 300000, "bpl_status": False}
    out = whatif.suggestions(e, p)
    # <= 2,50,000 moves S1; <= 1,00,000 moves S1 + S2 (S2 fails only on income and disability unknown)
    # <= 50,000 also moves S1 + S2, S3 still fails on bpl -> dominated by 1,00,000
    got = [(r["value"], r["schemes_no_longer_failing"]) for r in out["changeable"]]
    assert got == [(100000, 2), (250000, 1)]
    assert out["fixed"] == []
    assert out["changeable"][0]["sentence"] == ("If annual family income were at most ₹1,00,000, 2 schemes would "
                                                "no longer fail (1 likely eligible, 1 possibly eligible).")


def test_what_if_changes_only_reevaluate_affected_schemes_with_same_result():
    e = _engine([
        ("S1", [("annual_family_income", "less_than_or_equal", 250000, {"value_type": "number", "unit": "INR"})]),
        ("S2", [("age", "greater_than_or_equal", 18, {"value_type": "number", "unit": "years"})]),
    ])
    p = {"annual_family_income": 300000, "age": 20}
    base, new = whatif.run_what_if(e, p, {"annual_family_income": 200000})
    full = e.evaluate_all({**p, "annual_family_income": 200000})
    assert {k: v.status for k, v in new.items()} == {k: v.status for k, v in full.items()}
    assert new["S2"] is base["S2"]   # untouched scheme reused
    out = whatif.what_if(e, p, {"annual_family_income": 200000})
    assert [(c["scheme_id"], c["before"], c["after"]) for c in out["scheme_changes"]] == [
        ("S1", "NOT_ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED")]
    assert out["scheme_changes"][0]["flipped_conditions"][0]["before"] == "FAIL"
