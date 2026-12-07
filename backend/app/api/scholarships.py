"""Scholarship combination check API (Phase 9, CLAUDE.md rule 16, feature E2).

Shows conflict clauses and stated-amount estimates. It never says a combination is allowed or
forbidden; every clause is quoted from the scheme text with its section and the official page.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.eligibility import json_response
from app.eligibility.service import get_catalog, get_scholarship_index
from app.scholarships.combination import combination
from app.scholarships.index import ScholarshipIndex
from app.schemes.catalog import Catalog

router = APIRouter(prefix="/api/scholarships", tags=["scholarships"])

MAX_SCHEMES = 50


class CombinationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheme_ids: list[str] = Field(min_length=1, max_length=MAX_SCHEMES, description="scheme ids or slugs")


class SchemeRef(BaseModel):
    scheme_id: str
    scheme_name: str
    slug: str


class Warning(BaseModel):
    scheme_with_clause: SchemeRef
    other_schemes: list[SchemeRef]
    clause_type: Literal["existing_benefits_not_in", "source_sentence"]
    benefit_values: list[str]
    clause_text: str
    condition_id: str
    source_section_id: str | None
    anchor: str | None
    official_info_url: str | None
    message: str


class AmountSource(BaseModel):
    benefit_id: str
    amount: float | None
    minimum_amount: float | None
    maximum_amount: float | None
    original_source_sentence: str
    source_section_id: str | None
    anchor: str | None


class OutlayItem(AmountSource):
    note: str


class EstimateRange(BaseModel):
    frequency: str | None
    benefit_type: str
    min: float | None
    max: float | None
    label: Literal["estimate"]
    text: str
    sources: list[AmountSource]


class SchemeEstimate(SchemeRef):
    official_info_url: str | None
    amount_stated: bool
    amount_note: str | None
    ranges: list[EstimateRange]
    outlay_items: list[OutlayItem]


class CombinedRange(BaseModel):
    frequency: str
    min: float | None
    max: float | None
    label: Literal["Estimated combined range (derived)"]
    label_text: str
    text: str
    scheme_ids: list[str]


class CombinationResponse(BaseModel):
    scholarship_ids: list[str]
    non_scholarship_ids: list[str]
    warnings: list[Warning]
    estimates: list[SchemeEstimate]
    combined: list[CombinedRange]
    combined_excluded_scheme_ids: list[str]
    disclaimers: dict[str, str]


@router.post("/combination", response_model=CombinationResponse)
def scholarship_combination(req: CombinationRequest, catalog: Catalog = Depends(get_catalog),
                            index: ScholarshipIndex = Depends(get_scholarship_index)) -> Response:
    resolved = {raw: catalog.resolve(raw) for raw in req.scheme_ids}
    unknown = [raw for raw, sid in resolved.items() if sid is None]
    if unknown:
        raise HTTPException(status_code=404, detail={"message": "Unknown scheme ids.", "scheme_ids": unknown})
    return json_response(combination(index, catalog, [sid for sid in resolved.values() if sid is not None]))
