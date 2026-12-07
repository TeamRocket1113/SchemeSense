"""Household API (Phase 8, CLAUDE.md rule 15, feature E1).

The household travels only in POST bodies and is never stored or logged (rule 19). Every member's
merged profile is evaluated by the same engine as a single profile; nothing here decides eligibility.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app import disclaimers
from app.api.eligibility import (
    EvaluateResponse, Filters, FollowUpQuestion, effective_profile, grouped_results, json_response,
    selected_ids,
)
from app.api.schemes import (
    MAX_CHECKLIST_SCHEMES, ChecklistItem, ChecklistResponse, ChecklistScheme, RequiredBy, checklist_body,
)
from app.eligibility.engine import EligibilityEngine
from app.eligibility.models import EligibilityStatus
from app.eligibility.service import get_catalog, get_eligibility_engine
from app.household import service
from app.household.models import MAX_MEMBERS, SHARED_ATTRIBUTES, Household, merge
from app.schemes.catalog import Catalog
from app.vocab import PROFILE_FIELDS

router = APIRouter(prefix="/api/household", tags=["household"])

MAX_SELECTIONS = MAX_MEMBERS * 25


def household_disclaimers() -> dict[str, str]:
    return {**disclaimers.for_results(), "household": disclaimers.get("household"), "privacy": disclaimers.get("privacy")}


# ------------------------------------------------------------------------------------ schemas
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SkippedQuestion(_Strict):
    attribute: str
    member_id: str | None = Field(None, description="null for a household-level (shared) question")

    @field_validator("attribute")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in PROFILE_FIELDS:
            raise ValueError(f"not a structured profile attribute: {v}")
        return v


class HouseholdEvaluateRequest(_Strict):
    household: Household
    filters: Filters | None = None
    skipped: list[SkippedQuestion] = Field(default_factory=list)

    @model_validator(mode="after")
    def _skipped_members(self) -> HouseholdEvaluateRequest:
        ids = {m.member_id for m in self.household.members}
        for s in self.skipped:
            if s.member_id is not None and s.member_id not in ids:
                raise ValueError(f"skipped question names an unknown member: {s.member_id}")
            if (s.member_id is None) != (s.attribute in SHARED_ATTRIBUTES):
                raise ValueError(f"'{s.attribute}' is asked "
                                 f"{'for the household' if s.attribute in SHARED_ATTRIBUTES else 'per member'}")
        return self


class MemberResults(BaseModel):
    member_id: str
    label: str
    relation: str | None
    overridden_shared: list[str]
    results: EvaluateResponse


class MemberStatus(BaseModel):
    member_id: str
    label: str
    status: EligibilityStatus


class CombinedScheme(BaseModel):
    scheme_id: str
    scheme_name: str
    likely_eligible: list[MemberStatus]
    possibly_eligible: list[MemberStatus]


class HouseholdQuestion(FollowUpQuestion):
    level: Literal["shared", "member"]
    member_id: str | None
    member_label: str | None


class HouseholdRanked(BaseModel):
    attribute: str
    label: str
    level: Literal["shared", "member"]
    member_id: str | None
    member_label: str | None
    count: int


class HouseholdFollowUp(BaseModel):
    question: HouseholdQuestion | None
    ranking: list[HouseholdRanked]
    possibly_eligible_pairs: int
    done: bool


class HouseholdEvaluateResponse(BaseModel):
    members: list[MemberResults]
    combined: list[CombinedScheme]
    follow_up: HouseholdFollowUp
    disclaimers: dict[str, str]


class Selection(_Strict):
    member_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    scheme_id: str


class HouseholdChecklistRequest(_Strict):
    selections: list[Selection] = Field(min_length=1, max_length=MAX_SELECTIONS)


class NeededBy(BaseModel):
    member_id: str
    scheme_id: str
    scheme_name: str
    requirement_type: Literal["mandatory", "conditional", "optional"]


class HouseholdRequiredBy(RequiredBy):
    member_ids: list[str]


class HouseholdChecklistItem(ChecklistItem):
    required_by: list[HouseholdRequiredBy]
    needed_by: list[NeededBy]
    member_ids: list[str]


class HouseholdChecklistScheme(ChecklistScheme):
    member_ids: list[str]


class HouseholdChecklistResponse(ChecklistResponse):
    items: list[HouseholdChecklistItem]
    schemes: list[HouseholdChecklistScheme]


# ---------------------------------------------------------------------------------- endpoints
@router.post("/evaluate", response_model=HouseholdEvaluateResponse)
def evaluate(req: HouseholdEvaluateRequest, engine: EligibilityEngine = Depends(get_eligibility_engine),
             catalog: Catalog = Depends(get_catalog)) -> Response:
    hh = req.household
    profiles = {m.member_id: effective_profile(merge(hh.shared, m), req.filters) for m in hh.members}
    results = service.evaluate_members(engine, profiles, selected_ids(req.filters, engine, catalog))
    return json_response({
        "members": [{"member_id": m.member_id, "label": m.label, "relation": m.relation,
                     "overridden_shared": m.overrides(),
                     "results": grouped_results(results[m.member_id], catalog)} for m in hh.members],
        "combined": service.combined_view(hh.members, results),
        "follow_up": service.follow_up(hh.members, profiles, results,
                                       skipped={(s.member_id, s.attribute) for s in req.skipped}),
        "disclaimers": household_disclaimers(),
    })


@router.post("/checklist", response_model=HouseholdChecklistResponse)
def checklist(req: HouseholdChecklistRequest, catalog: Catalog = Depends(get_catalog)) -> Response:
    resolved = {s.scheme_id: catalog.resolve(s.scheme_id) for s in req.selections}
    unknown = [raw for raw, sid in resolved.items() if sid is None]
    if unknown:
        raise HTTPException(status_code=404, detail={"message": "Unknown scheme ids.", "scheme_ids": unknown})
    pairs = list(dict.fromkeys((s.member_id, resolved[s.scheme_id]) for s in req.selections))
    ids = list(dict.fromkeys(sid for _, sid in pairs))
    if len(ids) > MAX_CHECKLIST_SCHEMES:
        raise HTTPException(status_code=422, detail=f"At most {MAX_CHECKLIST_SCHEMES} distinct schemes.")
    body: dict[str, Any] = service.attach_members(checklist_body(catalog, ids), pairs)
    body["disclaimers"] = {**body["disclaimers"], "household": disclaimers.get("household")}
    return json_response(body)
