"""GET /api/meta/profile-schema: how to ask for every structured profile attribute.

Drives the profile form, the follow-up card and the what-if inputs, so the UI offers exactly the
values the API accepts (allowed values come from the Profile Literal types).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel

from app.api.eligibility import AllowedValue, json_response
from app.eligibility.questions import question
from app.household.models import SHARED_ATTRIBUTES
from app.vocab import PROFILE_FIELDS

router = APIRouter(prefix="/api/meta", tags=["meta"])

Group = Literal["location", "personal", "income", "education", "work", "family", "other"]

GROUPS: dict[str, Group] = {
    "state": "location", "domicile": "location", "rural_or_urban": "location", "residence_duration_years": "location",
    "citizenship": "location",
    "age": "personal", "gender": "personal", "social_category": "personal", "marital_status": "personal",
    "religion": "personal", "minority_community": "personal", "disability": "personal",
    "disability_percentage": "personal", "pregnant_or_lactating": "personal", "orphan_status": "personal",
    "senior_citizen": "personal",
    "annual_family_income": "income", "annual_income": "income", "monthly_family_income": "income",
    "monthly_income": "income", "bpl_status": "income", "income_tax_payer": "income",
    "family_income_tax_payer": "income", "receives_pension": "income", "existing_benefits": "income",
    "student_status": "education", "education_level": "education", "current_course_level": "education",
    "institution_type": "education", "marks_percentage": "education", "cgpa": "education",
    "occupation": "work", "employment_status": "work", "government_employee": "work",
    "registration_status": "work", "owns_agricultural_land": "work", "land_holding_area": "work",
    "farmer_category": "work",
    "family_member_age": "family", "family_member_disability": "family",
    "family_member_government_employee": "family",
}


class ProfileField(BaseModel):
    attribute: str
    label: str
    question_text: str
    input_type: Literal["number", "boolean", "enum", "enum_list"]
    unit: str | None
    is_list: bool
    allowed_values: list[AllowedValue]
    is_fixed: bool
    is_sensitive: bool
    is_shared_household: bool
    group: Group


@router.get("/profile-schema", response_model=list[ProfileField])
def profile_schema() -> Response:
    return json_response([
        {**question(a), "is_shared_household": a in SHARED_ATTRIBUTES, "group": GROUPS.get(a, "other")}
        for a in PROFILE_FIELDS
    ])
