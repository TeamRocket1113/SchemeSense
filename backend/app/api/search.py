"""GET /api/search: hybrid retrieval over scheme sections (no profile involved).

Hindi or Tamil queries are embedded as they are by the multilingual model and retrieve the
English sections directly; the dataset is never translated for retrieval (rule 14).
"""

from __future__ import annotations

import threading
import time
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text

from app.api.schemes import PrimaryAction, _resolve_categories
from app.config import get_settings
from app.db import SCHEMA, get_engine
from app.eligibility.service import get_catalog
from app.schemes.catalog import Catalog
from app.search import embedder as emb_mod
from app.search.hybrid import search as hybrid_search
from app.vocab import STATES

router = APIRouter(prefix="/api", tags=["search"])


class SectionHit(BaseModel):
    section_id: str
    section_type: str
    title: str | None
    snippet_html: str   # HTML-escaped text; only <mark> tags are added
    matched_by: list[Literal["keyword", "vector"]]
    anchor: str         # internal route: /schemes/{slug}#{section_id}


class SearchItem(BaseModel):
    scheme_id: str
    slug: str
    scheme_name: str
    state: str
    level: str
    categories: list[str]          # display names in the request language
    category_values: list[str]     # language-independent category values
    apply_url: str | None
    official_info_url: str | None
    primary_action: PrimaryAction | None
    score: float
    keyword_rank: int | None
    vector_rank: int | None
    sections: list[SectionHit]


class VectorStatus(BaseModel):
    used: bool
    model: str
    model_state: Literal["not_loaded", "loading", "ready", "unavailable"]
    model_version: str | None
    embedded_sections: int | None
    total_sections: int | None
    reason: str | None   # why vectors were not used (or are incomplete)


class SearchResponse(BaseModel):
    query: str
    lang: Literal["en", "hi", "ta"]
    mode: Literal["hybrid", "keyword_only"]
    # The one state or UT the query names, used as the scope (that state + Central schemes) when no
    # state filter was given; None when the query names no state or several. Off with scope_from_query=false.
    state_from_query: str | None = None
    vector: VectorStatus
    items: list[SearchItem]
    keyword_candidates: int
    vector_candidates: int
    latency_ms: float
    timings_ms: dict[str, float]


# ------------------------------------------------------------------ embedding coverage (cached)
_cov_lock = threading.Lock()
_cov: tuple[float, int, int] | None = None   # (checked_at, embedded rows, total sections)
COVERAGE_TTL_S = 60.0


def embedding_coverage() -> tuple[int, int]:
    global _cov
    with _cov_lock:
        if _cov is None or time.monotonic() - _cov[0] > COVERAGE_TTL_S:
            with get_engine().connect() as conn:
                n = conn.execute(text(f"SELECT count(*) FROM {SCHEMA}.scheme_embeddings WHERE model_name = :m"),
                                 {"m": get_settings().embedding_model}).scalar_one()
                total = conn.execute(text(f"SELECT count(*) FROM {SCHEMA}.scheme_sections")).scalar_one()
            _cov = (time.monotonic(), int(n), int(total))
        return _cov[1], _cov[2]


def reset_coverage_cache() -> None:
    global _cov
    with _cov_lock:
        _cov = None


def vector_status() -> VectorStatus:
    st = emb_mod.status()
    n, total = embedding_coverage()
    reason = None
    if st.state != "ready":
        reason = {"loading": "the query embedding model is still loading",
                  "not_loaded": "the query embedding model has not been loaded"}.get(st.state, st.reason)
    elif n == 0:
        reason = f"no embeddings stored for {st.model_name}; run `python -m app.embed`"
    used = st.state == "ready" and n > 0
    if used and n < total:
        reason = f"partial: {n} of {total} sections embedded; the rest are found by keyword only"
    return VectorStatus(used=used, model=st.model_name, model_state=st.state, model_version=st.model_version,
                        embedded_sections=n, total_sections=total, reason=reason)


@router.get("/search", response_model=SearchResponse)
def search(
    q: str = Query(..., min_length=1, max_length=300),
    lang: Literal["en", "hi", "ta"] = Query("en", description="UI language; retrieval is cross-lingual"),
    state: Literal[STATES + ("Pan India",)] | None = None,  # type: ignore[valid-type]
    include_central: bool = Query(False, description="with state: also include Central (Pan India) schemes"),
    level: Literal["Central", "State/UT"] | None = None,
    category: list[str] = Query(default_factory=list, description="category value or display name; any match"),
    k: int = Query(10, ge=1, le=50, description="number of schemes"),
    scope_from_query: bool = Query(True, description="scope to a state the query names (+ Central schemes)"),
    catalog: Catalog = Depends(get_catalog),
) -> SearchResponse:
    t0 = time.perf_counter()
    q = " ".join(q.split())
    cats = _resolve_categories(category, catalog)
    vs = vector_status()
    t_embed = time.perf_counter()
    qvec = emb_mod.embed_query_cached(q) if vs.used else None
    embed_ms = round((time.perf_counter() - t_embed) * 1000, 1)
    if vs.used and qvec is None:   # model vanished between the status check and the call
        vs = vs.model_copy(update={"used": False, "reason": "the query embedding model is unavailable"})
    with get_engine().connect() as conn:
        body = hybrid_search(conn, catalog, q=q, k=k, query_vector=qvec, model_name=vs.model, state=state,
                             include_central=include_central, level=level, category_values=cats,
                             scope_from_query=scope_from_query)
        conn.rollback()
    return SearchResponse(
        query=q, lang=lang, mode="hybrid" if vs.used else "keyword_only",
        state_from_query=body.get("state_from_query"), vector=vs,
        items=body["items"], keyword_candidates=body.get("keyword_candidates", 0),
        vector_candidates=body.get("vector_candidates", 0),
        latency_ms=round((time.perf_counter() - t0) * 1000, 1),
        timings_ms={"embed_query": embed_ms, **body["timings_ms"]},
    )
