"""Unit tests for hybrid search pieces that need no database or model."""

from __future__ import annotations

import hashlib
from types import MappingProxyType

from app.embed import Passage, plan, text_hash
from app.schemes.catalog import Catalog, Category, SchemeMeta
from app.search.hybrid import RRF_K, allowed_scheme_ids, fuse, marked_to_html
from app.sqlfiles import pgvector_index_ddl


def test_text_hash_is_sha256_of_utf8():
    assert text_hash("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert text_hash("தமிழ்") == hashlib.sha256("தமிழ்".encode("utf-8")).hexdigest()


def test_plan_skips_rows_with_the_same_hash_and_redoes_changed_ones():
    a, b, c = (Passage(s, t, text_hash(t)) for s, t in (("a", "x"), ("b", "y"), ("c", "z")))
    existing = {"a": text_hash("x"), "b": text_hash("old text")}
    assert [p.section_id for p in plan([a, b, c], existing)] == ["b", "c"]
    assert plan([a], {"a": a.text_hash}) == []


def test_index_ddl_comes_from_the_shipped_file():
    name, ddl = pgvector_index_ddl()
    assert name == "scheme_embeddings_hnsw"
    assert "USING hnsw" in ddl and "vector_cosine_ops" in ddl


def test_marked_snippet_is_escaped_before_marks_are_added():
    out = marked_to_html("<script>alert(1)</script> ⟦scholarship⟧ & more")
    assert out == "&lt;script&gt;alert(1)&lt;/script&gt; <mark>scholarship</mark> &amp; more"


def test_fuse_is_rrf_over_scheme_rankings():
    # keyword: S1 (sec a1), S2 (b1), S1 (a2)   vector: S2 (b2), S3 (c1)
    kw = [("a1", "S1", "description", None), ("b1", "S2", "faq", None), ("a2", "S1", "faq", None)]
    vec = [("b2", "S2", "benefits", None, 0.1), ("c1", "S3", "eligibility", None, 0.2)]
    out = fuse(kw, vec, k=10)
    scores = {s.scheme_id: s.score for s in out}
    assert scores["S2"] == 1 / (RRF_K + 2) + 1 / (RRF_K + 1)   # 2nd by keyword, 1st by vector
    assert scores["S1"] == 1 / (RRF_K + 1)                      # its best section decides; no double count
    assert scores["S3"] == 1 / (RRF_K + 2)
    assert [s.scheme_id for s in out] == ["S2", "S1", "S3"]
    s1 = next(s for s in out if s.scheme_id == "S1")
    assert [h.section_id for h in s1.sections] == ["a1", "a2"]
    s2 = next(s for s in out if s.scheme_id == "S2")
    assert {h.section_id: h.matched_by for h in s2.sections} == {"b1": ["keyword"], "b2": ["vector"]}
    assert len(fuse(kw, vec, k=1)) == 1


def test_fuse_keyword_only():
    out = fuse([("a1", "S1", "faq", None)], [], k=5)
    assert out[0].vector_rank is None and out[0].sections[0].matched_by == ["keyword"]


def _catalog() -> Catalog:
    edu, agri = Category("education_learning", "Education & Learning"), Category("agriculture", "Agriculture")

    def m(i, state, level, cats):
        return SchemeMeta(i, i, i, state, level, cats, None, None, False)

    schemes = {"tn": m("tn", "Tamil Nadu", "State/UT", (edu,)), "kl": m("kl", "Kerala", "State/UT", (agri,)),
               "c": m("c", "Pan India", "Central", (edu, agri))}
    return Catalog(MappingProxyType(schemes), MappingProxyType({}), (edu, agri), MappingProxyType({}),
                   MappingProxyType({}))


def test_structured_filters():
    cat = _catalog()
    f = lambda **kw: allowed_scheme_ids(cat, **{"state": None, "include_central": False, "level": None,  # noqa: E731
                                                "category_values": (), **kw})
    assert f() is None
    assert f(state="Tamil Nadu") == ["tn"]
    assert sorted(f(state="Tamil Nadu", include_central=True)) == ["c", "tn"]
    assert f(level="Central") == ["c"]
    assert sorted(f(category_values=["agriculture"])) == ["c", "kl"]
    assert f(state="Kerala", category_values=["education_learning"]) == []
