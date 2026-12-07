"""Typed models for the eligibility engine: Profile in, ConditionResult / SchemeResult out."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.vocab import (
    EDU_RANK, STATES, ApplicantType, EmploymentStatus, ExistingBenefit, FarmerCategory, Gender,
    InstitutionType, MaritalStatus, Occupation, Registration, Religion, RuralUrban, SocialCategory,
)


class Tri(StrEnum):
    """Three-valued logic result. StrEnum, so it compares equal to the reference's plain strings."""

    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class EligibilityStatus(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    LIKELY_ELIGIBLE_VERIFICATION_REQUIRED = "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED"
    POSSIBLY_ELIGIBLE = "POSSIBLY_ELIGIBLE"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"


StateName = Literal[STATES]  # type: ignore[valid-type]
EduLevel = Literal[tuple(EDU_RANK)]  # type: ignore[valid-type]


class Profile(BaseModel):
    """An applicant profile. Every attribute is optional: a missing value means UNKNOWN, never PASS.

    List attributes (occupation, registration_status, existing_benefits, employment_status):
    an empty list means "none", which is different from a missing value (unknown).
    Incomes (annual/monthly, family/personal) are separate attributes and never converted.
    """

    model_config = ConfigDict(extra="forbid")

    applicant_type: ApplicantType = "individual"
    include_non_individual: bool = False
    declarations: dict[str, bool] = Field(default_factory=dict)  # condition_id -> answer

    # numbers
    age: float | None = None
    family_member_age: float | None = None
    annual_family_income: float | None = None
    annual_income: float | None = None
    monthly_family_income: float | None = None
    monthly_income: float | None = None
    marks_percentage: float | None = None
    cgpa: float | None = None
    disability_percentage: float | None = None
    residence_duration_years: float | None = None
    land_holding_area: float | None = None  # hectares

    # booleans
    student_status: bool | None = None
    disability: bool | None = None
    bpl_status: bool | None = None
    owns_agricultural_land: bool | None = None
    minority_community: bool | None = None
    government_employee: bool | None = None
    receives_pension: bool | None = None
    pregnant_or_lactating: bool | None = None
    family_member_disability: bool | None = None
    income_tax_payer: bool | None = None
    orphan_status: bool | None = None
    family_member_government_employee: bool | None = None
    family_income_tax_payer: bool | None = None
    senior_citizen: bool | None = None

    # scalar enums
    state: StateName | None = None
    domicile: StateName | None = None
    gender: Gender | None = None
    social_category: SocialCategory | None = None
    citizenship: Literal["indian", "other"] | None = None
    rural_or_urban: RuralUrban | None = None
    marital_status: MaritalStatus | None = None
    religion: Religion | None = None
    education_level: EduLevel | None = None
    current_course_level: EduLevel | None = None
    institution_type: InstitutionType | None = None
    farmer_category: FarmerCategory | None = None

    # lists: [] = none, None/absent = unknown
    occupation: list[Occupation] | None = None
    registration_status: list[Registration] | None = None
    existing_benefits: list[ExistingBenefit] | None = None
    employment_status: list[EmploymentStatus] | None = None

    def to_engine_dict(self) -> dict[str, Any]:
        """Plain dict for the engine. None values are dropped so they stay UNKNOWN (as in the reference)."""
        return self.model_dump(exclude_none=True)


class ConditionResult(BaseModel):
    """One evaluated condition: the rule exactly as stored, the user's value, and the result."""

    model_config = ConfigDict(frozen=True)

    condition_id: str
    group_id: str
    attribute: str
    operator: str
    requirement: Any
    unit: str | None
    user_value: Any
    result: Tri
    note: str | None
    is_mandatory: bool
    is_exclusion: bool
    evaluation_mode: Literal["profile_attribute", "self_declaration"]
    original_source_sentence: str
    source_section_id: str | None
    extraction_confidence: float
    verification_status: str


class SchemeResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    scheme_id: str
    scheme_name: str
    status: EligibilityStatus
    reason: str | None = None                # set for NOT_APPLICABLE
    logic_result: Tri | None = None          # None for NOT_APPLICABLE
    no_rules_extracted: bool | None = None   # None for NOT_APPLICABLE
    verification_status: str
    failed: tuple[ConditionResult, ...] = ()   # mandatory FAIL rows (reference semantics)
    unknown: tuple[ConditionResult, ...] = ()  # mandatory UNKNOWN rows (reference semantics)
    trace: tuple[ConditionResult, ...] = ()    # every evaluated condition, in tree order
