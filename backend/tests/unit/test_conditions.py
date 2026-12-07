"""Per-operator / per-value_type condition tests, including edge cases."""

import pytest

from app.eligibility.engine import evaluate_condition
from app.eligibility.logic import FAIL, PASS, UNKNOWN
from tests.unit.rulebook_factory import one_condition


def ev(attribute, operator, value, profile, **kw):
    return evaluate_condition(one_condition(attribute, operator, value, **kw), profile)


def res(*a, **kw):
    return ev(*a, **kw)[0]


# ------------------------------------------------------------------ missing values
@pytest.mark.parametrize("profile", [{}, {"age": None}])
def test_missing_value_is_unknown_never_pass(profile):
    result, user_value, note = ev("age", "greater_than_or_equal", 18, profile, value_type="number")
    assert result == UNKNOWN
    assert user_value is None
    assert note == "profile has no value for 'age'"


def test_missing_value_unknown_for_every_operator():
    for op, val in [("equals", True), ("not_equals", True), ("in", ["SC"]), ("not_in", ["SC"]),
                    ("between", [18, 30]), ("less_than", 5), ("greater_than", 5), ("exists", None)]:
        assert res("x", op, val, {}) == UNKNOWN, op


# ------------------------------------------------------------------ numeric comparisons
@pytest.mark.parametrize(("op", "value", "expected"), [
    ("greater_than", 17, PASS), ("greater_than", 18, FAIL),
    ("greater_than_or_equal", 18, PASS), ("greater_than_or_equal", 19, FAIL),
    ("less_than", 19, PASS), ("less_than", 18, FAIL),
    ("less_than_or_equal", 18, PASS), ("less_than_or_equal", 17, FAIL),
    ("equals", 18, PASS), ("equals", 19, FAIL),
    ("not_equals", 19, PASS), ("not_equals", 18, FAIL),
])
def test_number_operators_at_boundary(op, value, expected):
    assert res("age", op, value, {"age": 18}, value_type="number", unit="years") == expected


def test_income_limit_fail_keeps_user_value():
    result, user_value, note = ev("annual_family_income", "less_than_or_equal", 250000.0,
                                  {"annual_family_income": 320000}, value_type="number", unit="INR")
    assert (result, user_value, note) == (FAIL, 320000, None)


def test_float_profile_value_compares_numerically():
    assert res("marks_percentage", "greater_than_or_equal", 60.0, {"marks_percentage": 60}) == PASS
    assert res("cgpa", "greater_than", 7.5, {"cgpa": 7.5}) == FAIL


def test_numeric_string_profile_value_is_converted_like_reference():
    assert res("age", "less_than_or_equal", 30, {"age": "25"}) == PASS


@pytest.mark.parametrize("bad", ["abc", [18], {"v": 1}])
def test_type_mismatch_is_unknown_with_reason(bad):
    result, user_value, note = ev("age", "greater_than_or_equal", 18, {"age": bad}, value_type="number")
    assert result == UNKNOWN
    assert user_value == bad
    assert note.startswith("type mismatch: ")


def test_type_mismatch_message_matches_python():
    assert ev("age", "less_than", 5, {"age": "abc"})[2] == "type mismatch: could not convert string to float: 'abc'"


# ------------------------------------------------------------------ between (inclusive)
@pytest.mark.parametrize(("age", "expected"), [
    (17, FAIL), (17.99, FAIL), (18, PASS), (24, PASS), (30, PASS), (30.01, FAIL), (31, FAIL),
])
def test_between_is_inclusive_on_both_bounds(age, expected):
    assert res("age", "between", [18, 30], {"age": age}, value_type="number_range") == expected


def test_between_type_mismatch():
    assert res("age", "between", [18, 30], {"age": "old"}) == UNKNOWN


# ------------------------------------------------------------------ in / not_in, lists
def test_in_scalar_enum():
    assert res("social_category", "in", ["SC", "ST"], {"social_category": "SC"}, value_type="enum_list") == PASS
    assert res("social_category", "in", ["SC", "ST"], {"social_category": "OBC"}, value_type="enum_list") == FAIL


def test_not_in_scalar_enum():
    assert res("social_category", "not_in", ["GENERAL"], {"social_category": "SC"}) == PASS
    assert res("social_category", "not_in", ["GENERAL"], {"social_category": "GENERAL"}) == FAIL


def test_in_list_attribute_any_overlap():
    assert res("occupation", "in", ["farmer", "fisher"], {"occupation": ["teacher", "fisher"]}) == PASS
    assert res("occupation", "in", ["farmer"], {"occupation": ["teacher"]}) == FAIL


def test_empty_list_means_none_not_unknown():
    # [] = "none of these": decided, not UNKNOWN.
    assert res("occupation", "in", ["farmer"], {"occupation": []}) == FAIL
    assert res("existing_benefits", "not_in", ["other_scholarship"], {"existing_benefits": []}) == PASS


def test_missing_list_is_unknown():
    assert res("occupation", "in", ["farmer"], {}) == UNKNOWN
    assert res("existing_benefits", "not_in", ["other_scholarship"], {"existing_benefits": None}) == UNKNOWN


def test_not_in_list_attribute():
    assert res("existing_benefits", "not_in", ["other_scholarship"],
               {"existing_benefits": ["other_scholarship"]}) == FAIL
    assert res("existing_benefits", "not_in", ["other_scholarship"],
               {"existing_benefits": ["other_pension"]}) == PASS


def test_in_with_scalar_requirement_is_wrapped():
    assert res("state", "in", "Kerala", {"state": "Kerala"}) == PASS


# ------------------------------------------------------------------ equals / not_equals
def test_boolean_equals():
    assert res("student_status", "equals", True, {"student_status": True}, value_type="boolean") == PASS
    assert res("student_status", "equals", True, {"student_status": False}, value_type="boolean") == FAIL
    assert res("bpl_status", "equals", False, {"bpl_status": False}, value_type="boolean") == PASS


def test_boolean_not_equals():
    assert res("minority_community", "not_equals", True, {"minority_community": False}) == PASS
    assert res("minority_community", "not_equals", True, {"minority_community": True}) == FAIL


def test_false_profile_value_is_a_value_not_missing():
    assert res("disability", "equals", False, {"disability": False}) == PASS


def test_enum_equals():
    assert res("gender", "equals", "female", {"gender": "female"}) == PASS
    assert res("gender", "equals", "female", {"gender": "male"}) == FAIL
    assert res("gender", "not_equals", "male", {"gender": "female"}) == PASS


def test_equals_against_list_profile_value_is_membership():
    assert res("occupation", "equals", "farmer", {"occupation": ["farmer", "fisher"]}) == PASS
    assert res("occupation", "not_equals", "farmer", {"occupation": ["fisher"]}) == PASS


# ------------------------------------------------------------------ exists / not_exists
def test_exists_and_not_exists():
    assert res("x", "exists", None, {"x": "something"}) == PASS
    assert res("x", "exists", None, {"x": 0}) == FAIL
    assert res("x", "not_exists", None, {"x": []}) == PASS
    assert res("x", "not_exists", None, {"x": ["a"]}) == FAIL


# ------------------------------------------------------------------ ordinal education
@pytest.mark.parametrize(("level", "expected"), [
    ("class_10", FAIL), ("class_12", PASS), ("diploma_or_iti", PASS), ("undergraduate", PASS),
    ("postdoctoral", PASS), ("class_11", FAIL),
])
def test_ordinal_compare(level, expected):
    result, _, note = ev("education_level", "greater_than_or_equal", "class_12",
                         {"education_level": level}, value_type="ordinal")
    assert result == expected
    assert note == "ordinal comparison"


def test_ordinal_class_10_below_class_9_is_not_lexical():
    # Lexically "class_10" < "class_9"; the ordinal scale must say 10 > 9.
    assert res("education_level", "greater_than_or_equal", "class_9", {"education_level": "class_10"},
               value_type="ordinal") == PASS


def test_ordinal_off_scale_is_unknown():
    for profile in ({"education_level": "grade_x"},):
        assert ev("education_level", "greater_than_or_equal", "class_12", profile,
                  value_type="ordinal")[1:] == ("grade_x", "ordinal value not on scale")
        assert res("education_level", "greater_than_or_equal", "class_12", profile, value_type="ordinal") == UNKNOWN
    assert res("education_level", "greater_than_or_equal", "bachelor", {"education_level": "class_12"},
               value_type="ordinal") == UNKNOWN


def test_education_level_string_requirement_is_ordinal_even_without_value_type():
    assert res("education_level", "greater_than_or_equal", "class_8", {"education_level": "class_10"},
               value_type="enum") == PASS


def test_education_level_in_list_is_set_membership_not_ordinal():
    assert res("education_level", "in", ["class_12", "undergraduate"], {"education_level": "class_12"},
               value_type="enum_list") == PASS
    assert res("education_level", "in", ["class_12"], {"education_level": "postgraduate"},
               value_type="enum_list") == FAIL


# ------------------------------------------------------------------ land units
def test_land_hectare():
    assert res("land_holding_area", "less_than_or_equal", 2.0, {"land_holding_area": 2.0}, unit="hectare") == PASS
    assert res("land_holding_area", "less_than_or_equal", 2.0, {"land_holding_area": 2.1}, unit="hectare") == FAIL


def test_land_acre_requirement_converted_to_hectares():
    # 5 acres = 2.02343 ha; the profile value is in hectares.
    assert res("land_holding_area", "less_than_or_equal", 5.0, {"land_holding_area": 2.0}, unit="acre") == PASS
    assert res("land_holding_area", "less_than_or_equal", 5.0, {"land_holding_area": 2.1}, unit="acre") == FAIL


def test_land_missing_unit_defaults_to_hectare():
    assert res("land_holding_area", "greater_than", 1.0, {"land_holding_area": 1.5}, unit=None) == PASS


@pytest.mark.parametrize("unit", ["bigha", "guntha", "bighectare", "gunthectare"])
def test_land_local_unit_is_unknown(unit):
    result, user_value, note = ev("land_holding_area", "less_than_or_equal", 5.0, {"land_holding_area": 1.0},
                                  unit=unit)
    assert result == UNKNOWN
    assert user_value == 1.0
    assert note == f"unit '{unit}' has no fixed conversion"


# ------------------------------------------------------------------ self-declarations
def test_self_declaration_unanswered_is_unknown():
    assert ev("other_special_conditions", "exists", None, {}, mode="self_declaration", value_type="self_declaration") \
        == (UNKNOWN, None, "self-declaration not answered")


@pytest.mark.parametrize(("answer", "expected"), [(True, PASS), (False, FAIL)])
def test_self_declaration_answered(answer, expected):
    p = {"declarations": {"S1-c001": answer}}
    assert ev("other_special_conditions", "exists", None, p, mode="self_declaration") == (expected, answer, "self-declared")


def test_self_declaration_ignores_profile_attributes_and_other_ids():
    p = {"other_special_conditions": True, "declarations": {"S1-c999": True}}
    assert res("other_special_conditions", "exists", None, p, mode="self_declaration") == UNKNOWN
