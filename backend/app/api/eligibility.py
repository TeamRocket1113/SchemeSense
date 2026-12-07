"""Eligibility API: evaluate a profile against all schemes and explain one scheme (Phase 3);
what-if, what-if suggestions and the smart follow-up question (Phase 4).

Profiles travel only in POST bodies (privacy rule 19) and are never stored or logged.
Decisions come from the deterministic engine; all display text from app.eligibility.explain.
"""

from __future__ import annotations

import re
from typing import Any, Literal

import orjson
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app import disclaimers
from app.eligibility.engine import EligibilityEngine
from app.eligibility import followup, whatif
from app.eligibility.explain import condition_view, format_value, group_label_text
from app.i18n.catalog import t
from app.schemes.detail import category_display
from app.eligibility.models import EligibilityStatus, Profile, SchemeResult, Tri
from app.eligibility.service import get_catalog, get_eligibility_engine
from app.schemes.catalog import Catalog
from app.vocab import PROFILE_FIELDS, STATES

router = APIRouter(prefix="/api/eligibility", tags=["eligibility"])

DISPLAY_LABELS = {   # English; the request's language comes from the `status.*` templates
    EligibilityStatus.ELIGIBLE: "Eligible",
    EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED: "Likely eligible — verification required",
    EligibilityStatus.POSSIBLY_ELIGIBLE: "Possibly eligible",
    EligibilityStatus.NOT_ELIGIBLE: "Not eligible",
    EligibilityStatus.NOT_APPLICABLE: "Not applicable to this applicant type",
}
NO_RULES_LABEL = "Possibly eligible — no rules could be extracted; check the official page"


# ------------------------------------------------------------------------------------ schemas
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Filters(_Strict):
    state: Literal[STATES + ("Pan India",)] | None = None  # type: ignore[valid-type]
    categories: list[str] = Field(default_factory=list, description="category value or display name; any match")
    level: Literal["Central", "State/UT"] | None = None
    include_non_individual: bool = False


class EvaluateRequest(_Strict):
    profile: Profile
    filters: Filters | None = None


class ExplainRequest(_Strict):
    profile: Profile


def _check_attributes(names) -> None:
    bad = sorted(set(names) - set(PROFILE_FIELDS))
    if bad:
        raise ValueError(f"not a structured profile attribute: {', '.join(bad)}")


class WhatIfRequest(_Strict):
    profile: Profile
    changes: dict[str, Any] = Field(min_length=1, max_length=len(PROFILE_FIELDS),
                                    description="attribute -> hypothetical value; null makes it unknown")

    @field_validator("changes")
    @classmethod
    def _known(cls, v: dict[str, Any]) -> dict[str, Any]:
        _check_attributes(v)
        return v


class SuggestionsRequest(_Strict):
    profile: Profile


class FollowUpRequest(_Strict):
    profile: Profile
    skipped: list[str] = Field(default_factory=list, description="attributes the user chose not to answer")

    @field_validator("skipped")
    @classmethod
    def _known(cls, v: list[str]) -> list[str]:
        _check_attributes(v)
        return v


class ConditionView(BaseModel):
    condition_id: str
    group_id: str
    attribute: str
    attribute_label: str
    operator: str
    requirement: Any
    unit: str | None
    requirement_text: str
    user_value: Any
    user_value_text: str | None
    result: Tri
    result_label: str
    note: str | None
    reason_text: str | None
    is_mandatory: bool
    is_exclusion: bool
    evaluation_mode: Literal["profile_attribute", "self_declaration"]
    question_text: str | None
    original_source_sentence: str
    source_section_id: str | None
    extraction_confidence: float
    verification_status: str
    line: str


class SchemeCard(BaseModel):
    scheme_id: str
    slug: str
    scheme_name: str
    state: str
    level: str
    categories: list[str]
    benefit_types: list[str]
    status: EligibilityStatus
    display_label: str
    verification_status: str
    no_rules_extracted: bool | None
    reason: str | None
    failed_conditions: list[ConditionView]
    unknown_conditions: list[ConditionView]
    counts: dict[Literal["pass", "fail", "unknown"], int]   # mandatory conditions only
    apply_url: str | None
    official_info_url: str | None
    deadline_note: str | None


class Totals(BaseModel):
    likely_eligible: int
    possibly_eligible: int
    not_eligible: int
    not_applicable: int


class EvaluateResponse(BaseModel):
    evaluated_count: int
    totals: Totals
    likely_eligible: list[SchemeCard]
    possibly_eligible: list[SchemeCard]
    not_eligible: list[SchemeCard]
    not_applicable_count: int
    disclaimers: dict[str, str]


class GroupNode(BaseModel):
    group_id: str
    operator: Literal["AND", "OR"]
    role: str
    label_text: str
    group_label: str | None
    is_mandatory: bool
    result: Tri
    original_source_text: str | None
    source_section_id: str | None
    conditions: list[ConditionView]
    children: list[GroupNode]


class ExplainResponse(BaseModel):
    scheme: SchemeCard
    roots: list[GroupNode]
    self_declarations: list[ConditionView]
    disclaimers: dict[str, str]


class ChangeApplied(BaseModel):
    attribute: str
    attribute_label: str
    from_: Any = Field(alias="from")
    to: Any
    from_text: str | None
    to_text: str | None
    is_fixed_attribute: bool


class FlippedCondition(BaseModel):
    condition_id: str
    attribute: str
    attribute_label: str
    requirement_text: str
    is_mandatory: bool
    before: Tri
    after: Tri
    line: str
    original_source_sentence: str
    source_section_id: str | None


class SchemeChange(BaseModel):
    scheme_id: str
    scheme_name: str
    before: EligibilityStatus
    after: EligibilityStatus
    flipped_conditions: list[FlippedCondition]


class WhatIfSummary(BaseModel):
    schemes_changed: int
    no_longer_failing: int
    to_likely: int
    to_possibly: int
    newly_failing: int
    transitions: dict[str, int]


class WhatIfResponse(BaseModel):
    changes_applied: list[ChangeApplied]
    evaluated_count: int
    scheme_changes: list[SchemeChange]
    summary: WhatIfSummary
    disclaimer: str


class Suggestion(BaseModel):
    attribute: str
    attribute_label: str
    direction: Literal["at_most", "at_least"]
    value: Any
    value_text: str
    current_value: Any
    current_value_text: str | None
    is_fixed_attribute: bool
    failing_conditions_targeted: int
    schemes_no_longer_failing: int
    to_likely: int
    to_possibly: int
    newly_failing: int
    scheme_ids: list[str]
    sentence: str
    note: str | None


class SuggestionsResponse(BaseModel):
    changeable: list[Suggestion]
    fixed: list[Suggestion]
    evaluated_count: int
    disclaimer: str


class AllowedValue(BaseModel):
    value: Any
    label: str


class FollowUpQuestion(BaseModel):
    attribute: str
    label: str
    question_text: str
    input_type: Literal["number", "boolean", "enum", "enum_list"]
    unit: str | None
    is_list: bool
    allowed_values: list[AllowedValue]
    is_fixed: bool
    is_sensitive: bool
    resolves_count: int
    why_text: str


class RankedAttribute(BaseModel):
    attribute: str
    label: str
    count: int


class FollowUpResponse(BaseModel):
    question: FollowUpQuestion | None
    ranking: list[RankedAttribute]
    possibly_eligible_count: int
    done: bool


# ------------------------------------------------------------------------------------ helpers
def json_response(body: Any) -> Response:
    """Serialise trusted, engine-built dicts directly.

    `response_model` still documents the shape (OpenAPI); re-validating ~4k condition rows per
    request would double the latency. tests/api validate every response against the models.
    orjson writes the same compact UTF-8 JSON as json.dumps(ensure_ascii=False, separators=(",", ":"))
    at a fraction of the cost (a 4-member household body is ~16 MB; Phase 12 latency report).
    """
    return Response(orjson.dumps(body, option=orjson.OPT_NON_STR_KEYS), media_type="application/json")


def _display_label(r: SchemeResult) -> str:
    if r.status == EligibilityStatus.POSSIBLY_ELIGIBLE and r.no_rules_extracted:
        return t("status.no_rules")
    return t(f"status.{r.status.value}")


_NA_TYPE = re.compile(r"^no eligibility rules for applicant type '(.+)'$")


def reason_text(reason: str | None) -> str | None:
    """The engine's NOT_APPLICABLE reason (fixed English, parity-tested) in the request's language."""
    if reason is None:
        return None
    if reason == "scheme targets non-individual applicants":
        return t("na.non_individual")
    m = _NA_TYPE.match(reason)
    return t("na.no_rules_for_type", type=format_value(m.group(1))) if m else reason


def _card(r: SchemeResult, catalog: Catalog) -> dict[str, Any]:
    m = catalog.schemes[r.scheme_id]
    mandatory = [t for t in r.trace if t.is_mandatory]
    return {
        "scheme_id": r.scheme_id, "slug": m.slug, "scheme_name": r.scheme_name, "state": m.state,
        "level": m.level, "categories": [category_display(c.value, c.display) for c in m.categories],
        "benefit_types": list(m.benefit_types),
        "status": r.status, "display_label": _display_label(r),
        "verification_status": r.verification_status, "no_rules_extracted": r.no_rules_extracted,
        "reason": reason_text(r.reason),
        "failed_conditions": [condition_view(c) for c in r.failed],
        "unknown_conditions": [condition_view(c) for c in r.unknown],
        "counts": {"pass": sum(t.result == Tri.PASS for t in mandatory),
                   "fail": sum(t.result == Tri.FAIL for t in mandatory),
                   "unknown": sum(t.result == Tri.UNKNOWN for t in mandatory)},
        "apply_url": m.apply_url,                      # only schemes.apply_url (rule 11)
        "official_info_url": m.official_info_url,
        "deadline_note": disclaimers.get("deadline_note") if m.application_text_mentions_date else None,
    }


def selected_ids(filters: Filters | None, engine: EligibilityEngine, catalog: Catalog) -> list[str] | None:
    """Scheme ids allowed by the filters, or None when no filter narrows the set."""
    if filters is None or (filters.state is None and not filters.categories and filters.level is None):
        return None
    wanted: set[str] = set()
    for raw in filters.categories:
        key = raw.strip().casefold()
        hits = {c.value for c in catalog.categories if key in (c.value.casefold(), c.display.casefold())}
        if not hits:
            raise HTTPException(status_code=422, detail=f"Unknown category: {raw!r}")
        wanted |= hits
    rb = engine.rb
    ids = rb.ids_for_state(filters.state) if filters.state else rb.scheme_order
    out = []
    for sid in ids:
        m = catalog.schemes[sid]
        if filters.level and m.level != filters.level:
            continue
        if wanted and not any(c.value in wanted for c in m.categories):
            continue
        out.append(sid)
    return out


def effective_profile(profile: Profile, filters: Filters | None) -> Profile:
    """The profile the engine sees: the filters' "show non-individual schemes" toggle is applied."""
    if filters and filters.include_non_individual and not profile.include_non_individual:
        return profile.model_copy(update={"include_non_individual": True})
    return profile


def grouped_results(results: dict[str, SchemeResult], catalog: Catalog) -> dict[str, Any]:
    """Phase 3 response body: cards grouped likely / possibly / not eligible, plus totals."""
    likely, possibly, not_eligible, not_applicable = [], [], [], 0
    for r in results.values():
        if r.status in (EligibilityStatus.ELIGIBLE, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED):
            likely.append(r)
        elif r.status == EligibilityStatus.POSSIBLY_ELIGIBLE:
            possibly.append(r)
        elif r.status == EligibilityStatus.NOT_ELIGIBLE:
            not_eligible.append(r)
        else:
            not_applicable += 1
    likely.sort(key=lambda r: r.scheme_name)
    possibly.sort(key=lambda r: (len(r.unknown), r.scheme_name))
    not_eligible.sort(key=lambda r: (len(r.failed), r.scheme_name))
    return {
        "evaluated_count": len(results),
        "totals": {"likely_eligible": len(likely), "possibly_eligible": len(possibly),
                   "not_eligible": len(not_eligible), "not_applicable": not_applicable},
        "likely_eligible": [_card(r, catalog) for r in likely],
        "possibly_eligible": [_card(r, catalog) for r in possibly],
        "not_eligible": [_card(r, catalog) for r in not_eligible],
        "not_applicable_count": not_applicable,
        "disclaimers": disclaimers.for_results(),
    }


# ---------------------------------------------------------------------------------- endpoints
@router.post("/evaluate", response_model=EvaluateResponse)
def evaluate(req: EvaluateRequest, engine: EligibilityEngine = Depends(get_eligibility_engine),
             catalog: Catalog = Depends(get_catalog)) -> Response:
    profile = effective_profile(req.profile, req.filters)
    results = engine.evaluate_all(profile, scheme_ids=selected_ids(req.filters, engine, catalog))
    return json_response(grouped_results(results, catalog))


@router.post("/explain/{scheme_id}", response_model=ExplainResponse)
def explain(scheme_id: str, req: ExplainRequest, engine: EligibilityEngine = Depends(get_eligibility_engine),
            catalog: Catalog = Depends(get_catalog)) -> Response:
    if scheme_id not in engine.rb.schemes:
        raise HTTPException(status_code=404, detail="Scheme not found.")
    group_results: dict[str, Tri] = {}
    r = engine.evaluate(scheme_id, req.profile, group_results=group_results)
    views = {c.condition_id: condition_view(c) for c in r.trace}

    def node(gid: str) -> dict[str, Any]:
        g = engine.rb.groups[gid]
        meta = catalog.groups[gid]
        return {
            "group_id": gid, "operator": g.logical_operator, "role": g.group_role,
            "label_text": group_label_text(g.group_role, g.logical_operator),
            "group_label": meta.group_label, "is_mandatory": g.is_mandatory, "result": group_results[gid],
            "original_source_text": meta.original_source_text, "source_section_id": meta.source_section_id,
            "conditions": [views[c.condition_id] for c in g.conditions],
            "children": [node(ch) for ch in g.children],
        }

    roots = ([] if r.status == EligibilityStatus.NOT_APPLICABLE
             else [node(g) for g in engine.applicable_roots(scheme_id, req.profile.applicant_type)])
    return json_response({
        "scheme": _card(r, catalog),
        "roots": roots,
        "self_declarations": [v for v in views.values() if v["evaluation_mode"] == "self_declaration"],
        "disclaimers": disclaimers.for_results(),
    })



def _hypothetical(profile: Profile, changes: dict[str, Any]) -> dict[str, Any]:
    """Validate the changes against the Profile vocabulary; return them in normalised form."""
    merged = profile.model_dump(exclude_none=True)
    merged.update({k: v for k, v in changes.items() if v is not None})
    try:
        p2 = Profile.model_validate(merged)
    except ValidationError as exc:
        errors = [{"loc": ["body", "changes", *e["loc"]], "msg": e["msg"], "type": e["type"]}
                  for e in exc.errors(include_url=False, include_context=False, include_input=False)]
        raise HTTPException(status_code=422, detail=errors) from None
    return {k: (getattr(p2, k) if v is not None else None) for k, v in changes.items()}


@router.post("/what-if", response_model=WhatIfResponse)
def what_if(req: WhatIfRequest, engine: EligibilityEngine = Depends(get_eligibility_engine)) -> Response:
    changes = _hypothetical(req.profile, req.changes)
    return json_response(whatif.what_if(engine, req.profile.to_engine_dict(), changes))


@router.post("/what-if/suggestions", response_model=SuggestionsResponse)
def what_if_suggestions(req: SuggestionsRequest,
                        engine: EligibilityEngine = Depends(get_eligibility_engine)) -> Response:
    return json_response(whatif.suggestions(engine, req.profile.to_engine_dict()))


@router.post("/follow-up", response_model=FollowUpResponse)
def follow_up(req: FollowUpRequest, engine: EligibilityEngine = Depends(get_eligibility_engine)) -> Response:
    return json_response(followup.follow_up(engine, req.profile.to_engine_dict(), skipped=set(req.skipped)))
