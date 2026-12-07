"""Section retrieval for chat answers: the Phase 6 hybrid retrievers, restricted to one scheme
when it is known, with sections of the question's type (benefits, documents, application
process, ...) always included for that scheme.

Hindi or Tamil questions are embedded as they are and match English text (rule 14). When the
query model or the stored vectors are unavailable, retrieval is keyword-only and says so.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.api.search import vector_status
from app.db import SCHEMA
from app.search import embedder as emb_mod
from app.schemes.catalog import Catalog
from app.search.hybrid import NAME_WEIGHT, RRF_K, keyword_search, query_terms, vector_search
from app.search.names import name_ranking

MAX_SECTIONS = 6
_ELIG = re.compile(r"(?i)\b(eligib\w*|criteria|who can|qualif\w*|age limit|income limit)\b|पात्र|योग्यता|தகுதி")
_BENEFIT = re.compile(r"(?i)\b(benefits?|amount|how much|money|stipend|subsidy|assistance|grant|pays?)\b"
                      r"|कितन|राशि|लाभ|எவ்வளவு|தொகை|நன்மை|பலன்")


@dataclass(frozen=True, slots=True)
class Section:
    section_id: str
    scheme_id: str
    section_type: str
    title: str | None
    text: str


@dataclass(frozen=True, slots=True)
class Retrieved:
    sections: list[Section]
    mode: str          # "hybrid" | "keyword_only"
    reason: str | None


def preferred_types(intent: str, message: str, asks_amount: bool) -> tuple[str, ...]:
    if intent == "documents":
        return ("documents",)
    if intent == "how_to_apply":
        return ("application_process",)
    if asks_amount or _BENEFIT.search(message):
        return ("benefits",)
    if _ELIG.search(message):
        return ("eligibility",)
    return ("description",)


def _query_vector(q: str) -> tuple[tuple[float, ...] | None, str, str | None, str]:
    vs = vector_status()
    if not vs.used:
        return None, "keyword_only", vs.reason, vs.model
    vec = emb_mod.embed_query_cached(q)
    if vec is None:
        return None, "keyword_only", "the query embedding model is unavailable", vs.model
    return vec, "hybrid", vs.reason, vs.model


def _load(conn: Connection, ids: Sequence[str]) -> dict[str, Section]:
    if not ids:
        return {}
    rows = conn.execute(text(
        f"SELECT section_id, scheme_id, section_type, section_title, cleaned_text "
        f"FROM {SCHEMA}.scheme_sections WHERE section_id = ANY(:ids)"), {"ids": list(ids)}).all()
    return {r.section_id: Section(r.section_id, r.scheme_id, r.section_type, r.section_title, r.cleaned_text)
            for r in rows}


def ranked_sections(conn: Connection, q: str, scheme_ids: list[str] | None, catalog: Catalog | None = None,
                    ) -> tuple[list[tuple[str, str, str]], str, str | None]:
    """[(section_id, scheme_id, section_type)] by section-level RRF of keyword and vector ranks,
    plus the scheme-name rank (search/names.py) for sections of schemes the query names."""
    vec, mode, reason, model = _query_vector(q)
    and_q, or_q = query_terms(conn, q)
    kw = keyword_search(conn, q, or_q, scheme_ids, and_q=and_q)
    vr = vector_search(conn, vec, model, scheme_ids) if vec is not None else []
    score: dict[str, float] = {}
    meta: dict[str, tuple[str, str]] = {}
    for i, (sid, scheme, stype, _t) in enumerate(kw, 1):
        score[sid] = score.get(sid, 0.0) + 1.0 / (RRF_K + i)
        meta[sid] = (scheme, stype)
    for i, (sid, scheme, stype, _t, _d) in enumerate(vr, 1):
        score[sid] = score.get(sid, 0.0) + 1.0 / (RRF_K + i)
        meta[sid] = (scheme, stype)
    if catalog is not None and len(scheme_ids or ()) != 1:
        bonus = {sch: NAME_WEIGHT / (RRF_K + i) for i, (sch, _c) in enumerate(name_ranking(catalog, q, scheme_ids), 1)}
        for sid, (scheme, _st) in meta.items():
            score[sid] += bonus.get(scheme, 0.0)
    order = sorted(score, key=lambda s: (-score[s], s))
    return [(s, *meta[s]) for s in order], mode, reason


def retrieve(conn: Connection, q: str, *, scheme_id: str | None, types: tuple[str, ...],
             allowed_scheme_ids: list[str] | None = None, catalog: Catalog | None = None) -> Retrieved:
    """Sections that may be cited. With a known scheme: that scheme's sections of the preferred
    types first, then its best-ranked other sections. Without one: the best-ranked scheme's
    sections (an answer cites one scheme, which the reply names)."""
    ids = [scheme_id] if scheme_id else allowed_scheme_ids
    ranked, mode, reason = ranked_sections(conn, q, ids, catalog)
    if scheme_id is None:
        if not ranked:
            return Retrieved([], mode, reason)
        # The scheme of the best section matching a preferred type, else of the best section.
        top = next((sch for _sid, sch, st in ranked if st in types), ranked[0][1])
        scheme_id = top
        ranked = [r for r in ranked if r[1] == top]
    typed = conn.execute(text(
        f"SELECT section_id FROM {SCHEMA}.scheme_sections WHERE scheme_id = :s AND section_type = ANY(:t) "
        f"ORDER BY section_order, section_id"), {"s": scheme_id, "t": list(types)}).scalars().all()
    chosen = list(dict.fromkeys([*typed, *(sid for sid, _s, st in ranked if st in types),
                                 *(sid for sid, _s, _st in ranked)]))[:MAX_SECTIONS]
    loaded = _load(conn, chosen)
    return Retrieved([loaded[s] for s in chosen if s in loaded], mode, reason)
