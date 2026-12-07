"""Deterministic explanation formatter: Indian number grouping, requirement rendering, lines."""

import pytest

from app.eligibility.engine import evaluate_condition
from app.eligibility.explain import (
    condition_view, format_indian_number, format_quantity, format_requirement, format_user_value,
    group_label_text,
)
from app.eligibility.models import ConditionResult, Tri
from tests.unit.rulebook_factory import one_condition


@pytest.mark.parametrize("x, out", [
    (0, "0"), (7, "7"), (999, "999"), (1000, "1,000"), (99999, "99,999"), (100000, "1,00,000"),
    (250000, "2,50,000"), (250000.0, "2,50,000"), (320000, "3,20,000"), (1200000, "12,00,000"),
    (12345678, "1,23,45,678"), (1000000000, "1,00,00,00,000"), (1500.5, "1,500.5"), (2.25, "2.25"),
    (0.8, "0.8"), (0.025, "0.025"), (1234.567, "1,234.567"), (0.00001, "0.00001"), (-250000, "-2,50,000"),
])
def test_indian_number_grouping(x, out):
    assert format_indian_number(x) == out


@pytest.mark.parametrize("bad", [True, None, "250000", float("nan"), float("inf")])
def test_indian_number_rejects_non_numbers(bad):
    with pytest.raises(ValueError):
        format_indian_number(bad)


@pytest.mark.parametrize("x, unit, out", [
    (250000, "INR", "₹2,50,000"), (60, "percent", "60%"), (1, "years", "1 year"), (21, "years", "21 years"),
    (2.5, "acre", "2.5 acres"), (1, "hectare", "1 hectare"), (7.5, "points_out_of_10", "7.5 out of 10"),
    (3, None, "3"), (4, "bighectare", "4 bighectare"),  # unlisted unit: shown as stored, never converted
])
def test_quantity(x, unit, out):
    assert format_quantity(x, unit) == out


@pytest.mark.parametrize("attr, op, value, unit, text, clause", [
    ("annual_family_income", "less_than_or_equal", 250000.0, "INR", "at most ₹2,50,000", "be at most ₹2,50,000"),
    ("annual_family_income", "less_than", 120000, "INR", "less than ₹1,20,000", "be less than ₹1,20,000"),
    ("age", "greater_than_or_equal", 18, "years", "at least 18 years", "be at least 18 years"),
    ("marks_percentage", "greater_than", 60, "percent", "more than 60%", "be more than 60%"),
    ("age", "between", [18, 40], "years", "between 18 and 40 years", "be between 18 and 40 years"),
    ("education_level", "greater_than_or_equal", "class_12", None, "at least Class 12", "be at least Class 12"),
    ("gender", "equals", "female", None, "Female", "be Female"),
    ("gender", "not_equals", "male", None, "not Male", "not be Male"),
    ("student_status", "equals", True, None, "Yes", "be Yes"),
    ("student_status", "not_equals", True, None, "No", "be No"),
    ("social_category", "in", ["SC", "ST", "OBC"], None, "one of SC, ST or OBC", "be one of SC, ST or OBC"),
    ("social_category", "in", ["GENERAL"], None, "General", "be General"),
    ("social_category", "not_in", ["SC", "ST"], None, "not any of SC or ST", "not be any of SC or ST"),
    ("state", "in", ["Tamil Nadu"], None, "Tamil Nadu", "be Tamil Nadu"),
    ("current_course_level", "in", ["diploma_or_iti", "phd"], None, "one of Diploma or ITI or PhD",
     "be one of Diploma or ITI or PhD"),
    ("occupation", "in", ["farmer"], None, "includes Farmer", "include Farmer"),
    ("occupation", "in", ["farmer", "fisher"], None, "includes any of Farmer or Fisher", "include any of Farmer or Fisher"),
    ("existing_benefits", "not_in", ["other_scholarship"], None, "does not include another scholarship",
     "not include another scholarship"),
    ("institution_type", "in", ["aicte_approved", "ugc_recognised", "government"], None,
     "one of AICTE-approved, UGC-recognised or Government", "be one of AICTE-approved, UGC-recognised or Government"),
])
def test_requirement_rendering(attr, op, value, unit, text, clause):
    r = format_requirement(attr, op, value, unit)
    assert (r.text, r.clause) == (text, clause)


def test_unknown_operator_raises():
    with pytest.raises(ValueError):
        format_requirement("age", "approximately", 5, "years")


@pytest.mark.parametrize("attr, value, unit, out", [
    ("annual_family_income", 320000.0, "INR", "₹3,20,000"),
    ("age", 21.0, "years", "21 years"),
    ("land_holding_area", 0.8, "acre", "0.8 hectares"),  # profile land is always hectares
    ("occupation", [], None, "none"),
    ("occupation", ["weaver", "farmer"], None, "Farmer and Weaver"),
    ("student_status", False, None, "No"),
    ("education_level", "undergraduate", None, "Undergraduate"),
    ("age", None, "years", None),
])
def test_user_value(attr, value, unit, out):
    assert format_user_value(attr, value, unit) == out


def _evaluated(attribute, operator, value, profile, **kw) -> ConditionResult:
    """Evaluate one synthetic condition with the real engine function, then build its result."""
    c = one_condition(attribute, operator, value, **kw)
    res, val, why = evaluate_condition(c, profile)
    d = dict(c.result_template)
    d.update(requirement=c.requirement(), user_value=val, result=res, note=why)
    return ConditionResult(**d)


def test_line_fail_matches_spec_example():
    c = _evaluated("annual_family_income", "less_than_or_equal", 250000, {"annual_family_income": 320000},
                   unit="INR", value_type="number")
    v = condition_view(c)
    assert c.result == Tri.FAIL
    assert v["line"] == "Annual family income must be at most ₹2,50,000 — you entered ₹3,20,000 → Fails"
    assert v["result_label"] == "✕ Fail"
    assert v["reason_text"] is None


def test_line_pass():
    c = _evaluated("age", "between", [18, 40], {"age": 21}, unit="years", value_type="number_range")
    assert condition_view(c)["line"] == "Age must be between 18 and 40 years — you entered 21 years → Passes"


def test_line_missing_value_is_unknown_not_pass():
    c = _evaluated("annual_family_income", "less_than_or_equal", 250000, {}, unit="INR", value_type="number")
    v = condition_view(c)
    assert c.result == Tri.UNKNOWN and v["user_value_text"] is None
    assert v["line"] == "Annual family income must be at most ₹2,50,000 — not provided → Unknown"
    assert v["reason_text"] == "not provided"


def test_line_unconvertible_land_unit_explains_unknown():
    c = _evaluated("land_holding_area", "less_than_or_equal", 5, {"land_holding_area": 1.0},
                   unit="bighectare", value_type="number")
    v = condition_view(c)
    assert c.result == Tri.UNKNOWN
    assert v["line"] == ("Land holding must be at most 5 bighectare — you entered 1 hectare → "
                         "Unknown (cannot compare: the rule's unit (bighectare) has no fixed conversion to hectares)")


def test_self_declaration_uses_source_sentence_as_question():
    kw = dict(mode="self_declaration", value_type="self_declaration")
    unanswered = condition_view(_evaluated("other_special_conditions", "exists", None, {}, **kw))
    assert unanswered["question_text"] == "source sentence for S1-c001"
    assert unanswered["line"] == "source sentence for S1-c001 — not answered → Unknown"
    yes = condition_view(_evaluated("other_special_conditions", "exists", None,
                                    {"declarations": {"S1-c001": True}}, **kw))
    assert yes["line"] == "source sentence for S1-c001 — you answered Yes → Passes"
    no = condition_view(_evaluated("other_special_conditions", "exists", None,
                                   {"declarations": {"S1-c001": False}}, **kw))
    assert no["line"] == "source sentence for S1-c001 — you answered No → Fails"


def test_view_keeps_every_rule_field_verbatim():
    c = _evaluated("age", "greater_than_or_equal", 18, {"age": 30}, unit="years", value_type="number")
    v = condition_view(c)
    for field, value in c.__dict__.items():
        assert v[field] == value


def test_group_labels():
    assert group_label_text("root", "AND") == "All of the following"
    assert group_label_text("clause_or", "OR") == "Any one of the following"
    assert group_label_text("conditional_scope", "OR").startswith("Conditional rule")
