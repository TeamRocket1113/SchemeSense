"""Scheme catalogue API (Phase 5): listing, detail, sections, readiness checklist, filter values.

CLAUDE.md rules 11-13: links only from the database (Apply = schemes.apply_url), merged checklist
from include_in_checklist rows, no deadlines (a note linking to the official page instead).

The data is a read-only snapshot, so GET responses are cached in process and sent with an ETag
(re-seeding requires a backend restart, which also clears the caches).
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text

from app.i18n.catalog import t, t_opt
from app.i18n.context import current_lang
from app import disclaimers
from app.db import SCHEMA, get_engine
from app.eligibility.service import get_catalog
from app.schemes import detail as detail_mod
from app.schemes.catalog import Catalog
from app.schemes.checklist import group_steps, load_document_rows, load_steps, merge_documents
from app.vocab import STATES

router = APIRouter(prefix="/api", tags=["schemes"])

APPLICANT_CLASSES = ("individual", "business", "organisation", "institution", "group", "government", "community")
CACHE_CONTROL = "public, max-age=3600"
MAX_CHECKLIST_SCHEMES = 50


# ------------------------------------------------------------------------------------ schemas
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PrimaryAction(BaseModel):
    kind: Literal["apply", "official"]
    label: str
    url: str


class Links(BaseModel):
    apply_url: str | None
    official_info_url: str | None
    primary_action: PrimaryAction | None


class DeadlineNote(BaseModel):
    text: str
    url: str | None


class SchemeSummary(Links):
    scheme_id: str
    slug: str
    scheme_name: str
    short_title: str | None
    state: str
    level: str
    categories: list[str]
    brief_description: str | None
    applicant_classes: list[str]
    evaluate_for_individual_profile: bool
    verification_status: str
    deadline_note: DeadlineNote | None


class SchemeList(BaseModel):
    items: list[SchemeSummary]
    total: int
    page: int
    page_size: int


class CategoryRef(BaseModel):
    value: str
    display: str


class VerificationBadge(BaseModel):
    status: str
    label: str
    note: str


class Overview(BaseModel):
    brief_description: str | None
    description: str | None
    target_beneficiaries: str | None
    section_ids: list[str]


class Benefit(BaseModel):
    benefit_id: str
    benefit_order: int
    benefit_type: str
    is_monetary: bool
    amount: float | None
    minimum_amount: float | None
    maximum_amount: float | None
    percentage: float | None
    interest_rate: float | None
    confidence: float | None
    frequency: str | None
    duration: str | None
    currency: str | None
    amounts_mentioned: str | None
    amount_basis: str | None
    conditions: str | None
    benefit_text: str
    original_source_sentence: str
    source_section_id: str | None
    extraction_flags: list[str]
    is_scheme_outlay: bool
    amount_stated: bool
    amount_text: str | None


class Benefits(BaseModel):
    items: list[Benefit]
    states_rupee_amount: bool
    section_ids: list[str]


class EligibilityInfo(BaseModel):
    condition_count: int | None
    structured_count: int | None
    self_declaration_count: int | None
    complexity: str | None
    section_ids: list[str]


class Step(BaseModel):
    step_id: str
    step_number: int
    original_marker: str | None
    sub_heading: str | None
    step_text: str
    step_detail: str | None
    contains_url: bool
    mentions_date: bool
    source_section_id: str | None


EntryKind = Literal["step", "description", "note", "contact", "tracking"]
Mode = Literal["online", "offline", "unspecified"]


class Application(BaseModel):
    modes: str | None
    submission_authority_text: str | None
    by_mode: dict[Mode, dict[EntryKind, list[Step]]]
    section_ids: list[str]


class RequiredBy(BaseModel):
    scheme_id: str
    scheme_name: str
    slug: str
    requirement_type: Literal["mandatory", "conditional", "optional"]
    requirement_types: list[Literal["mandatory", "conditional", "optional"]]
    document_names: list[str]
    applicable_conditions: list[str]
    satisfies_with_any_one: bool
    source_section_ids: list[str]
    document_ids: list[str]


class Alternative(BaseModel):
    checklist_key: str
    display_name: str


class ChecklistItem(BaseModel):
    checklist_key: str
    display_name: str
    requirement_level: Literal["mandatory", "conditional", "optional"]
    requirement_types: list[Literal["mandatory", "conditional", "optional"]]
    scheme_count: int
    required_by: list[RequiredBy]
    satisfies_with_any_one: bool
    alternatives: list[Alternative]
    applicable_conditions: list[str]
    example_wording: list[str]
    source_section_ids: list[str]


class Documents(BaseModel):
    items: list[ChecklistItem]
    section_ids: list[str]


class Faq(BaseModel):
    faq_id: str
    faq_order: int
    question: str
    answer: str | None
    pair_status: str
    section_id: str
    anchor: str


class Source(BaseModel):
    source_id: str
    source_label: str | None
    source_url: str
    source_domain: str | None
    source_type: str
    type_label: str
    file_format: str | None
    is_official: bool
    is_application_link: bool
    url_syntax_valid: bool
    source_status: str
    link_order: int


class Sources(BaseModel):
    official: list[Source]
    application: list[Source]
    guidelines: list[Source]
    help: list[Source]
    other: list[Source]


class Section(BaseModel):
    section_id: str
    section_type: str
    section_title: str | None
    section_order: int
    cleaned_text: str
    language: str
    anchor: str


class SchemeDetail(BaseModel):
    scheme_id: str
    slug: str
    scheme_name: str
    short_title: str | None
    state: str
    state_type: str
    level: str
    department: str | None
    categories: list[CategoryRef]
    subcategories: list[str]
    tags: list[str]
    applicant_classes: list[str]
    evaluate_for_individual_profile: bool
    verification_badge: VerificationBadge
    links: Links
    deadline_note: DeadlineNote | None
    overview: Overview
    benefits: Benefits
    eligibility: EligibilityInfo
    application: Application
    documents: Documents
    faqs: list[Faq]
    sources: Sources
    sections: list[Section]
    disclaimers: dict[str, str]


class SectionDetail(BaseModel):
    section_id: str
    scheme_id: str
    slug: str
    scheme_name: str
    section_type: str
    section_title: str | None
    section_order: int
    cleaned_text: str
    language: str
    anchor: str


class ChecklistRequest(_Strict):
    scheme_ids: list[str] = Field(min_length=1, max_length=MAX_CHECKLIST_SCHEMES,
                                  description="scheme ids or slugs; order is kept in required_by")

    @field_validator("scheme_ids")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class ChecklistScheme(Links):
    scheme_id: str
    slug: str
    scheme_name: str
    deadline_note: DeadlineNote | None
    by_mode: dict[Mode, dict[EntryKind, list[Step]]]


class ChecklistResponse(BaseModel):
    items: list[ChecklistItem]
    schemes: list[ChecklistScheme]
    counts: dict[Literal["mandatory", "conditional", "optional", "total"], int]
    disclaimers: dict[str, str]


class FilterValue(BaseModel):
    value: str
    display: str
    count: int


class StateValue(FilterValue):
    state_type: str
    level: str


# ------------------------------------------------------------------------------------ helpers
def _dumps(body: Any) -> bytes:
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _cached_response(request: Request, payload: tuple[bytes, str]) -> Response:
    body, etag = payload
    headers = {"ETag": etag, "Cache-Control": CACHE_CONTROL}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


def _with_etag(body: Any) -> tuple[bytes, str]:
    raw = _dumps(body)
    return raw, '"' + hashlib.sha256(raw).hexdigest()[:32] + '"'


def _resolve_categories(raw: list[str], catalog: Catalog) -> list[str]:
    values: list[str] = []
    for item in raw:
        key = item.strip().casefold()
        hits = [c.value for c in catalog.categories if key in (c.value.casefold(), c.display.casefold())]
        if not hits:
            raise HTTPException(status_code=422, detail=f"Unknown category: {item!r}")
        values += hits
    return sorted(set(values))


# The catalog is loaded once per process; caches are keyed by its identity so a reload is never stale.
# Every cache is also keyed by the display language (labels differ; data and rules do not).
@lru_cache(maxsize=256)
def _list_cached(catalog: Catalog, key: tuple, lang: str) -> tuple[bytes, str]:
    q, state, include_central, level, cats, ac, page, page_size = key
    with get_engine().connect() as conn:
        body = detail_mod.list_schemes(conn, catalog, q=q, state=state,
                                       include_central=include_central, level=level, category_values=list(cats),
                                       applicant_class=ac, page=page, page_size=page_size)
    return _with_etag(body)


@lru_cache(maxsize=512)
def _detail_cached(catalog: Catalog, scheme_id: str, lang: str) -> tuple[bytes, str]:
    with get_engine().connect() as conn:
        return _with_etag(detail_mod.scheme_detail(conn, catalog, scheme_id))


@lru_cache(maxsize=12)
def _states_cached(catalog: Catalog, lang: str) -> tuple[bytes, str]:
    with get_engine().connect() as conn:
        rows = conn.execute(text(
            f"SELECT state, state_type, level, count(*) AS n FROM {SCHEMA}.schemes "
            f"GROUP BY state, state_type, level ORDER BY (state = 'Pan India') DESC, state"
        )).all()
    return _with_etag([{"value": r.state, "display": t("states.pan_india") if r.state == "Pan India" else t_opt(f"state.{r.state}", r.state),
                        "count": r.n, "state_type": r.state_type, "level": r.level} for r in rows])


# ---------------------------------------------------------------------------------- endpoints
@router.get("/schemes", response_model=SchemeList)
def list_schemes(
    request: Request,
    q: str | None = Query(None, max_length=200, description="matches name, short title, tags, brief description"),
    state: Literal[STATES + ("Pan India",)] | None = None,  # type: ignore[valid-type]
    include_central: bool = Query(False, description="with state: also include Central (Pan India) schemes"),
    level: Literal["Central", "State/UT"] | None = None,
    category: list[str] = Query(default_factory=list, description="category value or display name; any match"),
    applicant_class: Literal[APPLICANT_CLASSES] | None = None,  # type: ignore[valid-type]
    page: int = Query(1, ge=1, le=1000),
    page_size: int = Query(20, ge=1, le=100),
    catalog: Catalog = Depends(get_catalog),
) -> Response:
    q = (q or "").strip() or None
    key = (q, state, include_central, level, tuple(_resolve_categories(category, catalog)), applicant_class,
           page, page_size)
    return _cached_response(request, _list_cached(catalog, key, current_lang()))


@router.get("/schemes/{id_or_slug}", response_model=SchemeDetail)
def get_scheme(id_or_slug: str, request: Request, catalog: Catalog = Depends(get_catalog)) -> Response:
    scheme_id = catalog.resolve(id_or_slug)
    if scheme_id is None:
        raise HTTPException(status_code=404, detail="Scheme not found.")
    return _cached_response(request, _detail_cached(catalog, scheme_id, current_lang()))


@router.get("/sections/{section_id}", response_model=SectionDetail)
def get_section(section_id: str, request: Request, catalog: Catalog = Depends(get_catalog)) -> Response:
    with get_engine().connect() as conn:
        body = detail_mod.section_detail(conn, catalog, section_id)
    if body is None:
        raise HTTPException(status_code=404, detail="Section not found.")
    return _cached_response(request, _with_etag(body))


@router.post("/checklist", response_model=ChecklistResponse)
def checklist(req: ChecklistRequest, catalog: Catalog = Depends(get_catalog)) -> Response:
    resolved = {raw: catalog.resolve(raw) for raw in req.scheme_ids}
    unknown = [raw for raw, sid in resolved.items() if sid is None]
    if unknown:
        raise HTTPException(status_code=404, detail={"message": "Unknown scheme ids.", "scheme_ids": unknown})
    ids = list(dict.fromkeys(sid for sid in resolved.values() if sid is not None))
    return Response(_dumps(checklist_body(catalog, ids)), media_type="application/json")


def checklist_body(catalog: Catalog, ids: list[str]) -> dict[str, Any]:
    """Merged checklist for resolved scheme ids (also used by the household checklist)."""
    metas = [catalog.schemes[s] for s in ids]
    with get_engine().connect() as conn:
        rows = load_document_rows(conn, ids)
        steps = load_steps(conn, ids)
    items = merge_documents(rows, {m.scheme_id: m.scheme_name for m in metas},
                            {m.scheme_id: m.slug for m in metas}, ids)
    counts = {lvl: sum(i["requirement_level"] == lvl for i in items) for lvl in ("mandatory", "conditional", "optional")}
    counts["total"] = len(items)
    return {
        "items": items,
        "schemes": [{"scheme_id": m.scheme_id, "slug": m.slug, "scheme_name": m.scheme_name,
                     **detail_mod.links_for(m), "deadline_note": detail_mod.deadline_note(m),
                     "by_mode": group_steps(steps.get(m.scheme_id, []))} for m in metas],
        "counts": counts,
        "disclaimers": {"data": disclaimers.get("data"), "privacy": disclaimers.get("privacy")},
    }


@router.get("/categories", response_model=list[FilterValue])
def categories(request: Request, catalog: Catalog = Depends(get_catalog)) -> Response:
    body = [{"value": c.value, "display": detail_mod.category_display(c.value, c.display),
             "count": catalog.category_counts[c.value]}
            for c in catalog.categories]
    return _cached_response(request, _with_etag(body))


@router.get("/states", response_model=list[StateValue])
def states(request: Request, catalog: Catalog = Depends(get_catalog)) -> Response:
    return _cached_response(request, _states_cached(catalog, current_lang()))
