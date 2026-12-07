"""Profile semantics and the fast (unvalidated) result construction."""

import pytest
from pydantic import ValidationError

from app.eligibility import ConditionResult, EligibilityEngine, Profile, SchemeResult
from app.eligibility.engine import fast_construct
from tests.unit.rulebook_factory import cond, group, rulebook, scheme


def test_missing_attributes_are_absent_not_none():
    d = Profile(age=21).to_engine_dict()
    assert d["age"] == 21
    assert "annual_family_income" not in d
    assert d["applicant_type"] == "individual"
    assert d["declarations"] == {}


def test_empty_list_survives_and_differs_from_missing():
    assert Profile(occupation=[]).to_engine_dict()["occupation"] == []
    assert "occupation" not in Profile().to_engine_dict()
    assert "occupation" not in Profile(occupation=None).to_engine_dict()


def test_incomes_are_separate_attributes():
    d = Profile(monthly_family_income=20000).to_engine_dict()
    assert "annual_family_income" not in d and "monthly_income" not in d


def test_profile_rejects_unknown_fields_and_bad_enums():
    with pytest.raises(ValidationError):
        Profile(income=5)  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        Profile(education_level="bachelor")
    with pytest.raises(ValidationError):
        Profile(state="Atlantis")


def test_every_vocabulary_attribute_is_on_the_profile():
    # DATA_DICTIONARY.md structured attribute vocabulary.
    vocab = {
        "occupation", "student_status", "state", "social_category", "age", "gender", "domicile", "disability",
        "institution_type", "annual_family_income", "current_course_level", "marital_status", "education_level",
        "registration_status", "existing_benefits", "bpl_status", "marks_percentage", "citizenship",
        "disability_percentage", "residence_duration_years", "rural_or_urban", "family_member_age",
        "annual_income", "owns_agricultural_land", "land_holding_area", "minority_community", "employment_status",
        "monthly_income", "government_employee", "receives_pension", "pregnant_or_lactating",
        "family_member_disability", "income_tax_payer", "monthly_family_income", "orphan_status",
        "family_member_government_employee", "farmer_category", "religion", "family_income_tax_payer", "cgpa",
        "senior_citizen",
    }
    assert vocab <= set(Profile.model_fields)


def test_fast_construct_equals_validated_models():
    e = EligibilityEngine(rulebook(
        [scheme()], [group("S1-g001")],
        [cond("S1-c001", "age", "between", [18, 30], value_type="number_range"),
         cond("S1-c002", "other_special_conditions", "exists", None, mode="self_declaration")]))
    r = e.evaluate("S1", {"age": 40})
    for c in r.trace:
        assert c == ConditionResult.model_validate(c.model_dump())
        assert c.model_fields_set == set(ConditionResult.model_fields)
    assert r == SchemeResult.model_validate(r.model_dump())
    assert SchemeResult.model_validate_json(r.model_dump_json()) == r
    na = EligibilityEngine(rulebook([scheme(individual=False)], [group("S1-g001")], [])).evaluate("S1", {})
    assert na == SchemeResult.model_validate(na.model_dump())


def test_fast_construct_requires_every_field_supplied():
    # Guard for the helper's contract: missing keys would silently drop defaults.
    m = fast_construct(SchemeResult, dict(SchemeResult(scheme_id="x", scheme_name="n", status="POSSIBLY_ELIGIBLE",
                                                        verification_status="UNVERIFIED")))
    assert m.trace == ()
