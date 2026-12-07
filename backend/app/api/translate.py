"""On-demand translation of scheme sections (Phase 11, CLAUDE.md rule 14).

POST /api/translate/sections translates `scheme_sections.cleaned_text` into Hindi or Tamil,
through the cache in `translations`. The response always carries the official English text, so
the UI shows it beside any translation; a translation the number guard rejects is never returned.
No profile data is involved.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.eligibility import json_response
from app.db import SCHEMA, get_engine
from app.eligibility.service import get_catalog
from app.i18n import glossary
from app.i18n.catalog import t
from app.i18n.service import translate_record
from app.i18n.translator import get_translator
from app.schemes.catalog import Catalog

router = APIRouter(prefix="/api/translate", tags=["translate"])

MAX_SECTIONS = 20


class SectionsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section_ids: list[str] = Field(min_length=1, max_length=MAX_SECTIONS)
    target_language: Literal["hi", "ta"]


class SectionTranslation(BaseModel):
    section_id: str
    scheme_id: str
    english_text: str
    translated_text: str | None
    target_language: Literal["hi", "ta"]
    status: Literal["translated", "cached", "rejected", "unavailable"]
    engine: str | None
    quality_status: str | None
    rejected_reason: str | None
    note: str | None


class TranslatorInfo(BaseModel):
    engine: str
    available: bool
    reason: str | None
    glossary_version: str


@router.get("/status", response_model=TranslatorInfo)
def status() -> TranslatorInfo:
    _, st = get_translator()
    return TranslatorInfo(engine=st.engine, available=st.available, reason=st.reason,
                          glossary_version=glossary.version())


@router.post("/sections", response_model=list[SectionTranslation])
def sections(req: SectionsRequest, catalog: Catalog = Depends(get_catalog)) -> Response:
    ids = list(dict.fromkeys(req.section_ids))
    db = get_engine()
    with db.connect() as conn:
        rows = {r.section_id: r for r in conn.execute(text(
            f"SELECT section_id, scheme_id, cleaned_text FROM {SCHEMA}.scheme_sections WHERE section_id = ANY(:ids)"),
            {"ids": ids})}
    unknown = [i for i in ids if i not in rows]
    if unknown:
        raise HTTPException(status_code=404, detail={"message": "Unknown section ids.", "section_ids": unknown})
    out = []
    for sid in ids:
        r = rows[sid]
        m = catalog.schemes.get(r.scheme_id)
        names = [m.scheme_name] if m else []
        tr = translate_record(db, source_table="scheme_sections", record_id=sid, field="cleaned_text",
                              english=r.cleaned_text, lang=req.target_language, keep_english=names)
        note = None
        if tr.status == "rejected":
            note = t("translation.rejected", lang=req.target_language)
        elif tr.status == "unavailable":
            note = t("translation.unavailable", lang=req.target_language)
        out.append({"section_id": sid, "scheme_id": r.scheme_id, "english_text": r.cleaned_text,
                    "target_language": req.target_language, "note": note, **tr.as_dict()})
    return json_response(out)
