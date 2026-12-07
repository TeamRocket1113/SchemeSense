"""Scheme-level semantics on synthetic condition trees: groups, roots, applicant types, status mapping."""

import pytest

from app.eligibility import EligibilityEngine, EligibilityStatus as S, Profile
from app.eligibility.logic import FAIL, PASS, UNKNOWN
from tests.unit.rulebook_factory import cond, group, rulebook, scheme


def engine(schemes, groups, conds):
    return EligibilityEngine(rulebook(schemes, groups, conds))




def age_cond(cid="S1-c001", group_id="S1-g001", **kw):
    return cond(cid, "age", "greater_than_or_equal", 18, group=group_id, value_type="number", **kw)


# ------------------------------------------------------------------ status mapping
def test_all_pass_unverified_is_likely_eligible():
    r = engine([scheme()], [group("S1-g001")], [age_cond()]).evaluate("S1", {"age": 20})
    assert r.status == S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED
    assert r.logic_result == PASS


def test_all_pass_verified_is_eligible():
    # Verified schemes do not exist in the data; this fixture only proves the code path.
    r = engine([scheme(verification="VERIFIED")], [group("S1-g001")], [age_cond()]).evaluate("S1", {"age": 20})
    assert r.status == S.ELIGIBLE


def test_fail_is_not_eligible_and_names_condition():
    r = engine([scheme()], [group("S1-g001")], [age_cond()]).evaluate("S1", {"age": 10})
    assert r.status == S.NOT_ELIGIBLE
    assert [c.condition_id for c in r.failed] == ["S1-c001"]
    f = r.failed[0]
    assert (f.requirement, f.user_value, f.result) == (18, 10, FAIL)
    assert f.original_source_sentence == "source sentence for S1-c001"
    assert f.source_section_id == "S1-elig-01"


def test_missing_is_possibly_eligible_with_unknown_listed():
    r = engine([scheme()], [group("S1-g001")], [age_cond()]).evaluate("S1", {})
    assert r.status == S.POSSIBLY_ELIGIBLE
    assert [c.condition_id for c in r.unknown] == ["S1-c001"]


# ------------------------------------------------------------------ mandatory flags
def test_non_mandatory_condition_shown_but_not_decisive():
    conds = [age_cond(), cond("S1-c002", "gender", "equals", "female", mandatory=False)]
    r = engine([scheme()], [group("S1-g001")], conds).evaluate("S1", {"age": 20, "gender": "male"})
    assert r.status == S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED
    assert [(c.condition_id, c.result) for c in r.trace] == [("S1-c001", PASS), ("S1-c002", FAIL)]
    assert r.failed == ()


def test_non_mandatory_child_group_excluded_from_decision():
    # CLAUDE.md rule 1. (The reference always includes child groups; see test_reference_quirk.py.)
    groups = [group("S1-g001"), group("S1-g002", parent="S1-g001", mandatory=False, role="clause")]
    conds = [age_cond(), cond("S1-c002", "gender", "equals", "female", group="S1-g002")]
    r = engine([scheme()], groups, conds).evaluate("S1", {"age": 20, "gender": "male"})
    assert r.status == S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED
    assert [c.condition_id for c in r.trace] == ["S1-c001", "S1-c002"]  # still displayed


def test_mandatory_child_group_is_decisive():
    groups = [group("S1-g001"), group("S1-g002", parent="S1-g001", role="clause")]
    conds = [age_cond(), cond("S1-c002", "gender", "equals", "female", group="S1-g002")]
    r = engine([scheme()], groups, conds).evaluate("S1", {"age": 20, "gender": "male"})
    assert r.status == S.NOT_ELIGIBLE


def test_no_mandatory_condition_guard_is_possibly_eligible():
    conds = [cond("S1-c001", "gender", "equals", "female", mandatory=False)]
    r = engine([scheme()], [group("S1-g001")], conds).evaluate("S1", {"gender": "female"})
    assert r.logic_result == UNKNOWN
    assert r.status == S.POSSIBLY_ELIGIBLE
    assert r.no_rules_extracted is True


def test_root_without_conditions_is_possibly_eligible_never_eligible():
    r = engine([scheme()], [group("S1-g001")], []).evaluate("S1", {"age": 30})
    assert r.status == S.POSSIBLY_ELIGIBLE
    assert r.no_rules_extracted is True
    assert r.trace == ()


# ------------------------------------------------------------------ AND / OR trees
def _or_tree():
    """root AND [ age>=18, OR[ SC/ST, income<=250000 ], OR[ AND[female, widowed], disability ] ]"""
    groups = [
        group("S1-g001"),
        group("S1-g002", parent="S1-g001", op="OR", role="clause_or"),
        group("S1-g003", parent="S1-g001", op="OR", role="clause_or"),
        group("S1-g004", parent="S1-g003", op="AND", role="clause"),
    ]
    conds = [
        age_cond(),
        cond("S1-c002", "social_category", "in", ["SC", "ST"], group="S1-g002", value_type="enum_list"),
        cond("S1-c003", "annual_family_income", "less_than_or_equal", 250000, group="S1-g002", value_type="number"),
        cond("S1-c004", "gender", "equals", "female", group="S1-g004"),
        cond("S1-c005", "marital_status", "in", ["widowed"], group="S1-g004"),
        cond("S1-c006", "disability", "equals", True, group="S1-g003", value_type="boolean"),
    ]
    return engine([scheme()], groups, conds)


@pytest.mark.parametrize(("profile", "expected"), [
    ({"age": 30, "social_category": "SC", "disability": True}, S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED),
    ({"age": 30, "social_category": "OBC", "annual_family_income": 100000, "gender": "female",
      "marital_status": "widowed"}, S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED),
    ({"age": 30, "social_category": "OBC", "annual_family_income": 900000, "disability": True}, S.NOT_ELIGIBLE),
    ({"age": 30, "social_category": "OBC", "disability": True}, S.POSSIBLY_ELIGIBLE),   # OR: FAIL + UNKNOWN
    ({"age": 30, "social_category": "SC", "gender": "male", "disability": False}, S.NOT_ELIGIBLE),
    ({"age": 30, "social_category": "SC", "gender": "female", "disability": False}, S.POSSIBLY_ELIGIBLE),
    ({"age": 12, "social_category": "SC", "disability": True}, S.NOT_ELIGIBLE),
])
def test_nested_and_or(profile, expected):
    assert _or_tree().evaluate("S1", profile).status == expected


def test_full_tree_trace_kept_in_order():
    r = _or_tree().evaluate("S1", {})
    # Depth-first, a group's own conditions before its child groups (reference order):
    # g001: c001 | g002: c002 c003 | g003: c006, then child g004: c004 c005
    assert [c.condition_id for c in r.trace] == ["S1-c001", "S1-c002", "S1-c003", "S1-c006", "S1-c004", "S1-c005"]
    assert {c.group_id for c in r.trace} == {"S1-g001", "S1-g002", "S1-g003", "S1-g004"}


# ------------------------------------------------------------------ roots & applicant type
def _multi_root():
    groups = [
        group("S1-g001", applicant_group="individual"),
        group("S1-g002", applicant_group="business|organisation"),
        group("S1-g003", applicant_group="individual|group"),
    ]
    conds = [age_cond(group_id="S1-g001"),
             cond("S1-c002", "registration_status", "in", ["udyam_msme"], group="S1-g002"),
             cond("S1-c003", "gender", "equals", "female", group="S1-g003")]
    return engine([scheme()], groups, conds)


def test_all_applicable_roots_are_anded():
    e = _multi_root()
    assert e.applicable_roots("S1", "individual") == ["S1-g001", "S1-g003"]
    assert e.evaluate("S1", {"age": 30, "gender": "male"}).status == S.NOT_ELIGIBLE
    r = e.evaluate("S1", {"age": 30, "gender": "female", "registration_status": []})
    assert r.status == S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED
    assert "S1-c002" not in {c.condition_id for c in r.trace}  # business root not evaluated


def test_non_individual_applicant_uses_its_roots():
    e = _multi_root()
    assert e.applicable_roots("S1", "business") == ["S1-g002"]
    r = e.evaluate("S1", {"applicant_type": "business", "registration_status": ["udyam_msme"]})
    assert r.status == S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED


def test_no_roots_for_applicant_type_is_not_applicable():
    r = _multi_root().evaluate("S1", {"applicant_type": "government"})
    assert r.status == S.NOT_APPLICABLE
    assert r.reason == "no eligibility rules for applicant type 'government'"


def test_unspecified_root_applies_to_individuals_only():
    e = engine([scheme()], [group("S1-g001", applicant_group="unspecified")], [age_cond()])
    assert e.applicable_roots("S1", "individual") == ["S1-g001"]
    assert e.applicable_roots("S1", "business") == []


def test_non_individual_scheme_hidden_from_individuals_by_default():
    e = engine([scheme(individual=False)], [group("S1-g001", applicant_group="business|individual")], [age_cond()])
    r = e.evaluate("S1", {"age": 30})
    assert r.status == S.NOT_APPLICABLE
    assert r.reason == "scheme targets non-individual applicants"
    assert e.evaluate("S1", {"age": 30, "include_non_individual": True}).status == \
        S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED
    assert e.evaluate("S1", {"age": 30, "applicant_type": "business"}).status == \
        S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED


# ------------------------------------------------------------------ self-declarations in a scheme
def test_self_declaration_drives_scheme_status():
    conds = [age_cond(), cond("S1-c002", "other_special_conditions", "exists", None, mode="self_declaration")]
    e = engine([scheme()], [group("S1-g001")], conds)
    assert e.evaluate("S1", {"age": 30}).status == S.POSSIBLY_ELIGIBLE
    assert e.evaluate("S1", {"age": 30, "declarations": {"S1-c002": True}}).status == \
        S.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED
    assert e.evaluate("S1", {"age": 30, "declarations": {"S1-c002": False}}).status == S.NOT_ELIGIBLE


# ------------------------------------------------------------------ evaluate_all & state index
def _states():
    schemes = [scheme("A", state="Pan India"), scheme("B", state="Kerala"), scheme("C", state="Tamil Nadu")]
    groups = [group(f"{s}-g001", scheme=s) for s in "ABC"]
    conds = [age_cond(f"{s}-c001", f"{s}-g001", scheme=s) for s in "ABC"]
    return engine(schemes, groups, conds)


def test_state_restricts_to_state_plus_pan_india():
    e = _states()
    assert set(e.evaluate_all({"state": "Kerala"})) == {"A", "B"}
    assert set(e.evaluate_all({"state": "Ladakh"})) == {"A"}
    assert set(e.evaluate_all({})) == {"A", "B", "C"}
    assert set(e.evaluate_all({"state": "Kerala"}, restrict_to_state=False)) == {"A", "B", "C"}
    assert set(e.evaluate_all({"state": "Kerala"}, scheme_ids=["B", "C"])) == {"B"}


def test_profile_model_and_dict_give_same_results():
    e = _states()
    p = Profile(state="Kerala", age=20)
    assert e.evaluate_all(p) == e.evaluate_all(p.to_engine_dict())


def test_rulebook_is_immutable():
    e = _states()
    with pytest.raises(TypeError):
        e.rb.schemes["X"] = None  # type: ignore[index]
    with pytest.raises(AttributeError):
        e.rb.groups["A-g001"].is_mandatory = False  # type: ignore[misc]
    c = e.rb.groups["A-g001"].conditions[0]
    assert isinstance(c.value, int)


def test_list_requirements_are_frozen_and_results_get_fresh_copies():
    e = engine([scheme()], [group("S1-g001")], [cond("S1-c001", "social_category", "in", ["SC"])])
    assert e.rb.groups["S1-g001"].conditions[0].value == ("SC",)
    r1 = e.evaluate("S1", {"social_category": "SC"})
    r1.trace[0].requirement.append("ST")  # a caller mutating its copy...
    r2 = e.evaluate("S1", {"social_category": "ST"})
    assert r2.trace[0].requirement == ["SC"]  # ...never changes the rules
    assert r2.status == S.NOT_ELIGIBLE
