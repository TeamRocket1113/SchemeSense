"""Life-event entry points API (Phase 8, CLAUDE.md rule 18, feature E4).

`apply` only proposes: it returns the pre-filled profile and the list of changed fields for the
user to see and edit. It never evaluates eligibility.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from app import life_events
from app.api.eligibility import FollowUpQuestion, json_response
from app.eligibility.models import Profile
from app.eligibility.questions import question
from app.i18n.catalog import t

router = APIRouter(prefix="/api/life-events", tags=["life-events"])


class LifeEventFilters(BaseModel):
    categories: list[str]
    level: Literal["Central", "State/UT"] | None


class LifeEventOut(BaseModel):
    id: str
    title: str
    icon: str
    description: str
    prefill: dict[str, Any]
    add_to_lists: dict[str, list[str]]
    prompts: list[str]
    filters: LifeEventFilters


class ApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: Profile = Field(default_factory=Profile)


class ChangedField(BaseModel):
    attribute: str
    from_: Any = Field(alias="from")
    to: Any


class PromptQuestion(FollowUpQuestion):
    resolves_count: int | None = None   # not computed: a life event never evaluates
    why_text: str | None = None


class ApplyResponse(BaseModel):
    event_id: str
    proposed_profile: Profile
    changed_fields: list[ChangedField]
    prompts: list[PromptQuestion]
    filters: LifeEventFilters
    note: str


NOTE = ("These fields are suggestions from the life event you picked. Check and edit them before "
        "seeing results; nothing has been evaluated yet.")   # English; `life_event.note` in the catalogs


@router.get("", response_model=list[LifeEventOut])
def list_events() -> Response:
    return json_response([life_events.describe(e) for e in life_events.LIFE_EVENTS])


@router.post("/{event_id}/apply", response_model=ApplyResponse)
def apply(event_id: str, req: ApplyRequest) -> Response:
    e = life_events.BY_ID.get(event_id)
    if e is None:
        raise HTTPException(status_code=404, detail="Life event not found.")
    proposed, changed, prompts = life_events.apply(e, req.profile)
    return json_response({
        "event_id": e.id,
        "proposed_profile": proposed.model_dump(exclude_none=True, mode="json"),
        "changed_fields": changed,
        "prompts": [{**question(a), "resolves_count": None, "why_text": None} for a in prompts],
        "filters": {"categories": list(e.categories), "level": e.level},
        "note": t("life_event.note"),
    })
