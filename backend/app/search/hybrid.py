"""Hybrid section search: Postgres full-text + pgvector cosine, fused with Reciprocal Rank Fusion.

1. Structured filters (state, level, category) select the allowed schemes from the in-memory
   catalog; both retrievers only see sections of those schemes.
2. Keyword retriever: `scheme_sections.search_tsv` (English config). Sections matching every
   query term rank first (websearch_to_tsquery), then sections matching any term, by ts_rank_cd.
3. Vector retriever: `scheme_embeddings` (query embedded as "query: <q>"), cosine distance via
   the HNSW index with an iterative scan so filters do not starve the result list.
   Query normalisation (number groupings, -ise/-ize) and the state named in a query are in
   search/query.py; a query naming one state is scoped to it plus Central schemes.
4. Each retriever's section list is turned into a scheme ranking (a scheme takes the rank of its
   best section); the two scheme rankings are fused with RRF (k = 60). Each scheme keeps its best
   sections, ordered by section-level RRF, with a highlighted snippet.

When the query model is unavailable or no vectors are stored, only step 2 runs and the response
says so (`mode = "keyword_only"` and the reason). Nothing is faked.
"""

from __future__ import annotations

import html
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.schemes.detail import category_display
from app.db import SCHEMA
from app.schemes.catalog import Catalog
from app.schemes.detail import links_for
from app.search.names import name_ranking
from app.search.query import keyword_queries, state_in_query, uses_web_syntax

RRF_K = 60
CANDIDATES = 150            # sections fetched per retriever
NAME_WEIGHT = 1.0           # RRF weight of the scheme-name ranking (search/names.py)
NAME_SECTIONS = 40          # sections fetched for name-matched schemes the retrievers missed
SECTIONS_PER_SCHEME = 3
HNSW_EF_SEARCH = 200
SNIPPET_CHARS = 260
_SEL_START, _SEL_STOP = "⟦", "⟧"   # ⟦ ⟧ markers, replaced by <mark> after HTML-escaping


@dataclass(slots=True)
class Hit:
    section_id: str
    scheme_id: str
    section_type: str
    title: str | None
    keyword_rank: int | None = None   # 1-based
    vector_rank: int | None = None
    vector_distance: float | None = None

    @property
    def rrf(self) -> float:
        return sum(1.0 / (RRF_K + r) for r in (self.keyword_rank, self.vector_rank) if r is not None)

    @property
    def matched_by(self) -> list[str]:
        return [n for n, r in (("keyword", self.keyword_rank), ("vector", self.vector_rank)) if r is not None]


@dataclass(slots=True)
class SchemeHit:
    scheme_id: str
    score: float
    keyword_rank: int | None
    vector_rank: int | None
    sections: list[Hit] = field(default_factory=list)


def allowed_scheme_ids(catalog: Catalog, *, state: str | None, include_central: bool, level: str | None,
                       category_values: Sequence[str]) -> list[str] | None:
    """Scheme ids passing the structured filters; None means "no filter"."""
    if not (state or level or category_values):
        return None
    cats = set(category_values)
    out = []
    for m in catalog.schemes.values():
        if state and not (m.state == state or (include_central and state != "Pan India" and m.state == "Pan India")):
            continue
        if level and m.level != level:
            continue
        if cats and not cats.intersection(c.value for c in m.categories):
            continue
        out.append(m.scheme_id)
    return out


def query_terms(conn: Connection, q: str) -> tuple[str | None, str | None]:
    """(AND tsquery, OR tsquery) text with number and spelling alternatives (see search/query.py)."""
    return keyword_queries(conn, q)


def keyword_search(conn: Connection, q: str, or_q: str | None, scheme_ids: list[str] | None,
                   limit: int = CANDIDATES, and_q: str | None = None) -> list[tuple[str, str, str, str | None]]:
    if not or_q:
        return []
    flt = "AND s.scheme_id = ANY(:ids)" if scheme_ids is not None else ""
    # Quoted phrases, -exclusions and OR keep websearch_to_tsquery's meaning for the AND query.
    aq = ("to_tsquery('simple', :andq)" if and_q and not uses_web_syntax(q)
          else "websearch_to_tsquery('english', :q)")
    rows = conn.execute(text(
        f"SELECT s.section_id, s.scheme_id, s.section_type, s.section_title "
        f"FROM {SCHEMA}.scheme_sections s, {aq} aq, to_tsquery('simple', :orq) oq "
        f"WHERE s.search_tsv @@ oq {flt} "
        f"ORDER BY (s.search_tsv @@ aq) DESC, ts_rank_cd(s.search_tsv, oq, 1) DESC, s.section_id "
        f"LIMIT :lim"
    ), {"q": q, "orq": or_q, "andq": and_q, "ids": scheme_ids, "lim": limit}).all()
    return [tuple(r) for r in rows]


def vector_search(conn: Connection, vec: Sequence[float], model_name: str, scheme_ids: list[str] | None,
                  limit: int = CANDIDATES) -> list[tuple[str, str, str, str | None, float]]:
    flt = "AND s.scheme_id = ANY(:ids)" if scheme_ids is not None else ""
    lit = "[" + ",".join(f"{x:.7g}" for x in vec) + "]"
    # SET LOCAL needs a transaction; the caller's connection is in one (SQLAlchemy autobegin).
    conn.execute(text(f"SET LOCAL hnsw.ef_search = {HNSW_EF_SEARCH}"))
    conn.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    rows = conn.execute(text(
        f"WITH nn AS MATERIALIZED ("
        f"  SELECT e.section_id, s.scheme_id, s.section_type, s.section_title, "
        f"         e.embedding <=> CAST(:v AS vector) AS d "
        f"  FROM {SCHEMA}.scheme_embeddings e JOIN {SCHEMA}.scheme_sections s USING (section_id) "
        f"  WHERE e.model_name = :m {flt} "
        f"  ORDER BY d LIMIT :lim) "
        f"SELECT * FROM nn ORDER BY d, section_id"   # relaxed_order: restore exact order
    ), {"v": lit, "m": model_name, "ids": scheme_ids, "lim": limit}).all()
    return [tuple(r) for r in rows]


def fuse(keyword: list[tuple], vector: list[tuple], k: int,
         names: Sequence[tuple[str, float]] = ()) -> list[SchemeHit]:
    """Fuse the keyword and vector rankings with RRF, plus the scheme-name ranking (names.py)
    when the query names schemes. Name-matched schemes need at least one section in `keyword`
    or `vector` (the caller fetches them) to be returned."""
    hits: dict[str, Hit] = {}
    for i, (sid, scheme, stype, title) in enumerate(keyword, 1):
        hits[sid] = Hit(sid, scheme, stype, title, keyword_rank=i)
    for i, (sid, scheme, stype, title, d) in enumerate(vector, 1):
        h = hits.setdefault(sid, Hit(sid, scheme, stype, title))
        h.vector_rank, h.vector_distance = i, float(d)

    def scheme_ranking(attr: str) -> dict[str, int]:
        ranked = sorted((h for h in hits.values() if getattr(h, attr) is not None), key=lambda h: getattr(h, attr))
        out: dict[str, int] = {}
        for h in ranked:
            out.setdefault(h.scheme_id, len(out) + 1)
        return out

    kw, vec = scheme_ranking("keyword_rank"), scheme_ranking("vector_rank")
    name_rank = {sid: i for i, (sid, _cov) in enumerate(names, 1)}
    by_scheme: dict[str, list[Hit]] = defaultdict(list)
    for h in hits.values():
        by_scheme[h.scheme_id].append(h)
    schemes = []
    for scheme_id, hs in by_scheme.items():
        kr, vr = kw.get(scheme_id), vec.get(scheme_id)
        score = sum(1.0 / (RRF_K + r) for r in (kr, vr) if r is not None)
        if scheme_id in name_rank:
            score += NAME_WEIGHT / (RRF_K + name_rank[scheme_id])
        hs.sort(key=lambda h: (-h.rrf, h.section_id))
        schemes.append(SchemeHit(scheme_id, score, kr, vr, hs[:SECTIONS_PER_SCHEME]))
    schemes.sort(key=lambda s: (-s.score, min((r for r in (s.keyword_rank, s.vector_rank) if r is not None),
                                              default=CANDIDATES + 1), s.scheme_id))
    return schemes[:k]


def name_sections(conn: Connection, q: str, or_q: str | None, named: Sequence[tuple[str, float]],
                  keyword: list[tuple], vector: list[tuple]) -> list[tuple[str, str, str, str | None]]:
    """Sections for name-matched schemes that neither retriever returned, so they can be shown.
    Their own sections that match the query's words first, otherwise their opening sections.
    Appended after the keyword list, so they never improve any scheme's keyword rank."""
    seen = {r[1] for r in keyword} | {r[1] for r in vector}
    missing = [sid for sid, _c in named if sid not in seen]
    if not missing:
        return []
    rows = keyword_search(conn, q, or_q, missing, limit=NAME_SECTIONS)
    have = {r[1] for r in rows}
    rest = [sid for sid in missing if sid not in have]
    if rest:
        rows += [tuple(r) for r in conn.execute(text(
            f"SELECT DISTINCT ON (scheme_id) section_id, scheme_id, section_type, section_title "
            f"FROM {SCHEMA}.scheme_sections WHERE scheme_id = ANY(:ids) "
            f"ORDER BY scheme_id, section_order, section_id"), {"ids": rest}).all()]
    return rows


def _plain_snippet(t: str) -> str:
    t = " ".join(t.split())
    if len(t) <= SNIPPET_CHARS:
        return html.escape(t)
    cut = t.rfind(" ", 0, SNIPPET_CHARS)
    return html.escape(t[: cut if cut > 0 else SNIPPET_CHARS]) + " …"


def marked_to_html(fragment: str) -> str:
    """HTML-escape a ts_headline fragment, then turn the ⟦ ⟧ markers into <mark> tags."""
    esc = html.escape(" ".join(fragment.split()))
    return esc.replace(_SEL_START, "<mark>").replace(_SEL_STOP, "</mark>")


def snippets(conn: Connection, section_ids: list[str], or_q: str | None) -> dict[str, str]:
    if not section_ids:
        return {}
    if not or_q:
        rows = conn.execute(text(
            f"SELECT section_id, cleaned_text FROM {SCHEMA}.scheme_sections WHERE section_id = ANY(:ids)"
        ), {"ids": section_ids}).all()
        return {r.section_id: _plain_snippet(r.cleaned_text) for r in rows}
    opts = (f"StartSel={_SEL_START}, StopSel={_SEL_STOP}, MaxWords=40, MinWords=18, "
            f"MaxFragments=2, FragmentDelimiter=\" … \"")
    rows = conn.execute(text(
        f"SELECT section_id, cleaned_text, "
        f"       ts_headline('english', cleaned_text, to_tsquery('simple', :orq), :opts) AS h, "
        f"       search_tsv @@ to_tsquery('simple', :orq) AS matched "
        f"FROM {SCHEMA}.scheme_sections WHERE section_id = ANY(:ids)"
    ), {"ids": section_ids, "orq": or_q, "opts": opts}).all()
    return {r.section_id: (marked_to_html(r.h) if r.matched else _plain_snippet(r.cleaned_text)) for r in rows}


def search(conn: Connection, catalog: Catalog, *, q: str, k: int, query_vector: Sequence[float] | None,
           model_name: str, state: str | None, include_central: bool, level: str | None,
           category_values: Sequence[str], scope_from_query: bool = True) -> dict[str, Any]:
    t0 = time.perf_counter()
    state_from_query = state_in_query(q) if scope_from_query and state is None else None
    if state_from_query:
        state, include_central = state_from_query, True
    ids = allowed_scheme_ids(catalog, state=state, include_central=include_central, level=level,
                             category_values=category_values)
    if ids is not None and not ids:
        return {"items": [], "state_from_query": state_from_query,
                "timings_ms": {"total": round((time.perf_counter() - t0) * 1000, 1)}}
    and_q, or_q = query_terms(conn, q)
    t1 = time.perf_counter()
    kw = keyword_search(conn, q, or_q, ids, and_q=and_q)
    t2 = time.perf_counter()
    vec = vector_search(conn, query_vector, model_name, ids) if query_vector is not None else []
    named = name_ranking(catalog, q, ids)
    kw = kw + name_sections(conn, q, or_q, named, kw, vec)
    t3 = time.perf_counter()
    fused = fuse(kw, vec, k, named)
    snip = snippets(conn, [h.section_id for s in fused for h in s.sections], or_q)
    t4 = time.perf_counter()
    items = []
    for s in fused:
        m = catalog.schemes[s.scheme_id]
        items.append({
            "scheme_id": m.scheme_id, "slug": m.slug, "scheme_name": m.scheme_name, "state": m.state,
            "level": m.level, "categories": [category_display(c.value, c.display) for c in m.categories],
            "category_values": [c.value for c in m.categories],
            **links_for(m),
            "score": round(s.score, 6), "keyword_rank": s.keyword_rank, "vector_rank": s.vector_rank,
            "sections": [{
                "section_id": h.section_id, "section_type": h.section_type, "title": h.title,
                "snippet_html": snip.get(h.section_id, ""), "matched_by": h.matched_by,
                "anchor": f"/schemes/{m.slug}#{h.section_id}",
            } for h in s.sections],
        })
    ms = lambda a, b: round((b - a) * 1000, 1)  # noqa: E731
    return {"items": items, "state_from_query": state_from_query, "keyword_candidates": len(kw),
            "vector_candidates": len(vec),
            "timings_ms": {"terms": ms(t0, t1), "keyword": ms(t1, t2), "vector": ms(t2, t3),
                           "fuse_snippets": ms(t3, t4), "total": ms(t0, t4)}}
