"""Phase 6: GET /api/search (hybrid retrieval) — hand-picked English cases, scenario 10, filters,
snippets and the keyword-only fallback.

Gold cases live in eval/search_cases.py and were fixed before any result was seen.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.search import embedder as emb_mod
from eval.search_cases import CASES, SCENARIO_10, SCHOLARSHIP_WORDS

MARK_ONLY_TAGS = re.compile(r"<(?!/?mark>)[^>]*>")


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        loaded = emb_mod.wait_until_loaded(600)
        st = emb_mod.status()
        if not loaded or st.state != "ready":
            pytest.fail(f"query embedding model not ready ({st.state}: {st.reason}); hybrid search cannot be "
                        "validated. Install the 'embed' extra and make the model downloadable or cached.")
        yield c


def search(client, **params) -> dict:
    r = client.get("/api/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_hybrid_mode_is_reported(client):
    body = search(client, q="scholarship for girls")
    assert body["mode"] == "hybrid"
    v = body["vector"]
    assert v["used"] and v["model"] == "intfloat/multilingual-e5-base" and v["model_state"] == "ready"
    assert v["embedded_sections"] == v["total_sections"] == 62785 and v["reason"] is None
    assert body["keyword_candidates"] > 0 and body["vector_candidates"] > 0


@pytest.mark.parametrize("case", CASES, ids=[c.note for c in CASES])
def test_english_case_finds_gold_scheme_in_top5(client, case):
    body = search(client, q=case.en, k=10)
    ids = [it["scheme_id"] for it in body["items"]]
    assert case.gold_scheme_id in ids[:5], (
        f"gold {case.note} not in top 5; got {[it['scheme_name'] for it in body['items'][:5]]}")


def _relevant_tn_scholarship(item: dict) -> bool:
    """Fixed in advance: a Tamil Nadu scheme that is a scholarship by the rule-16 definition.
    The category ("Education & Learning") is checked on its language-independent value
    (education_learning): `categories` holds display names
    in the request language (Phase 11), so a Hindi request would never show the English name."""
    name = item["scheme_name"].lower()
    return item["state"] == "Tamil Nadu" and (
        any(w in name for w in SCHOLARSHIP_WORDS) or "education_learning" in item["category_values"])


@pytest.mark.parametrize("lang", ["hi", "ta"])
def test_scenario10_cross_language_query_retrieves_english_sections(client, db_engine, lang):
    from sqlalchemy import text

    body = search(client, q=SCENARIO_10[lang], lang=lang, k=10)
    assert body["mode"] == "hybrid" and body["lang"] == lang
    top5 = body["items"][:5]
    relevant = [it["scheme_name"] for it in top5 if _relevant_tn_scholarship(it)]
    assert len(relevant) >= 3, f"only {len(relevant)}/5 relevant: {[it['scheme_name'] for it in top5]}"
    # The sections that matched are the English dataset text (nothing was translated in advance),
    # found by the vector retriever (the English full-text index cannot match Devanagari/Tamil).
    sec_ids = [s["section_id"] for it in top5 for s in it["sections"]]
    assert all("vector" in s["matched_by"] for it in top5 for s in it["sections"][:1])
    with db_engine.connect() as conn:
        langs = conn.execute(text("SELECT DISTINCT language FROM schemesense.scheme_sections "
                                  "WHERE section_id = ANY(:ids)"), {"ids": sec_ids}).scalars().all()
    assert langs == ["en"]


def test_results_are_grouped_by_scheme_with_best_sections(client):
    body = search(client, q="pension for widows", k=10)
    ids = [it["scheme_id"] for it in body["items"]]
    assert len(ids) == len(set(ids)) == 10
    scores = [it["score"] for it in body["items"]]
    assert scores == sorted(scores, reverse=True)
    for it in body["items"]:
        assert 1 <= len(it["sections"]) <= 3
        for s in it["sections"]:
            assert s["section_id"].startswith(it["scheme_id"])
            assert s["section_type"] in {"description", "eligibility", "benefits", "documents",
                                         "application_process", "faq"}
            assert s["anchor"] == f"/schemes/{it['slug']}#{s['section_id']}"
            assert s["snippet_html"] and not MARK_ONLY_TAGS.search(s["snippet_html"])


def test_keyword_hits_are_highlighted(client):
    body = search(client, q="sericulture loan", k=5)
    kw_sections = [s for it in body["items"] for s in it["sections"] if "keyword" in s["matched_by"]]
    assert kw_sections and all("<mark>" in s["snippet_html"] for s in kw_sections)


def test_structured_filters_apply_to_both_retrievers(client):
    body = search(client, q="scholarship", state="Tamil Nadu", k=20)
    assert body["items"] and {it["state"] for it in body["items"]} == {"Tamil Nadu"}
    body = search(client, q="scholarship", state="Tamil Nadu", include_central=True, k=50)
    assert {it["state"] for it in body["items"]} <= {"Tamil Nadu", "Pan India"}
    body = search(client, q="farmer loan", level="Central", k=20)
    assert body["items"] and {it["level"] for it in body["items"]} == {"Central"}
    body = search(client, q="pension", category="Agriculture, Rural & Environment", k=20)
    assert all("Agriculture, Rural & Environment" in it["categories"] for it in body["items"])
    assert client.get("/api/search", params={"q": "x", "category": "no-such-category"}).status_code == 422
    assert client.get("/api/search", params={"q": "x", "state": "Atlantis"}).status_code == 422
    assert client.get("/api/search", params={"q": ""}).status_code == 422


def test_links_come_from_the_database(client, db_engine):
    from sqlalchemy import text

    body = search(client, q="post matric scholarship", k=10)
    with db_engine.connect() as conn:
        rows = {r.scheme_id: r for r in conn.execute(text(
            "SELECT scheme_id, apply_url, official_info_url FROM schemesense.schemes WHERE scheme_id = ANY(:i)"
        ), {"i": [it["scheme_id"] for it in body["items"]]})}
    for it in body["items"]:
        r = rows[it["scheme_id"]]
        assert it["apply_url"] == (r.apply_url or None)
        assert it["official_info_url"] == (r.official_info_url or None)


def test_keyword_only_fallback_is_reported_and_fakes_no_vectors(client):
    saved = (emb_mod.get_query_embedder(), emb_mod.status())
    emb_mod.set_for_tests(None, emb_mod.EmbedderStatus("unavailable", saved[1].model_name,
                                                       reason="model could not be downloaded (simulated)"))
    try:
        body = search(client, q=CASES[2].en, k=10)
        assert body["mode"] == "keyword_only"
        assert body["vector"]["used"] is False
        assert body["vector"]["reason"] == "model could not be downloaded (simulated)"
        assert body["vector_candidates"] == 0 and body["items"]
        assert all(s["matched_by"] == ["keyword"] for it in body["items"] for s in it["sections"])
        # A Tamil query has no English lexemes: keyword-only search honestly finds nothing.
        body = search(client, q=SCENARIO_10["ta"], lang="ta")
        assert body["mode"] == "keyword_only" and body["items"] == []
        h = client.get("/api/health").json()["embeddings"]
        assert h["search_mode"] == "keyword_only" and h["query_model_state"] == "unavailable"
    finally:
        emb_mod.set_for_tests(*saved)
    assert search(client, q="scholarship")["mode"] == "hybrid"


def test_state_named_in_query_scopes_search_and_is_reported(client):
    body = search(client, q="maternity assistance for women workers in Chhattisgarh", k=20)
    assert body["state_from_query"] == "Chhattisgarh"
    assert body["items"] and {it["state"] for it in body["items"]} <= {"Chhattisgarh", "Pan India"}
    off = search(client, q="maternity assistance for women workers in Chhattisgarh", k=20, scope_from_query="false")
    assert off["state_from_query"] is None
    # An explicit state filter wins over the query text.
    body = search(client, q="scholarship in Chhattisgarh", state="Tamil Nadu", k=10)
    assert body["state_from_query"] is None and {it["state"] for it in body["items"]} == {"Tamil Nadu"}
    assert search(client, q="pension for widows", k=5)["state_from_query"] is None
