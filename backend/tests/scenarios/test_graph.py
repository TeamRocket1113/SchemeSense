"""Phase 9, scenario 13: "unlocks N schemes" counts equal a direct database count (CLAUDE.md rule 17)."""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.graph import SubgraphResponse, UnlocksResponse
from app.graph.mapping import DOCUMENT_EVIDENCES
from app.main import app
from tests.scenario_profiles import TN_STUDENT

UNLOCK_SQL = text(
    "SELECT checklist_key, count(DISTINCT scheme_id) AS n FROM schemesense.documents_required "
    "WHERE include_in_checklist AND scheme_id = ANY(:ids) GROUP BY checklist_key")
EVIDENCE_SQL = text(
    "SELECT d.checklist_key, c.attribute, count(DISTINCT c.condition_id) AS n "
    "FROM schemesense.scheme_conditions c JOIN (SELECT DISTINCT scheme_id, checklist_key FROM "
    "schemesense.documents_required WHERE include_in_checklist AND scheme_id = ANY(:ids)) d USING (scheme_id) "
    "WHERE c.evaluation_mode = 'profile_attribute' GROUP BY 1, 2")


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def all_ids(db_engine) -> list[str]:
    with db_engine.connect() as conn:
        return [r[0] for r in conn.execute(text("SELECT scheme_id FROM schemesense.schemes ORDER BY scheme_id"))]


def _unlocks(client, body: dict[str, Any]) -> dict[str, Any]:
    r = client.post("/api/graph/unlocks", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    UnlocksResponse.model_validate(data)
    return data


def _check_against_sql(db_engine, ids: list[str], data: dict[str, Any]) -> None:
    with db_engine.connect() as conn:
        expected = {r.checklist_key: r.n for r in conn.execute(UNLOCK_SQL, {"ids": ids})}
        evidence = {(r.checklist_key, r.attribute): r.n for r in conn.execute(EVIDENCE_SQL, {"ids": ids})}
    got = {it["checklist_key"]: it["unlocks_count"] for it in data["items"]}
    assert got == expected
    for it in data["items"]:
        assert it["unlocks_count"] == len(it["schemes"]) == len({s["scheme_id"] for s in it["schemes"]})
        assert {s["scheme_id"] for s in it["schemes"]} <= set(ids)
        assert [e["attribute"] for e in it["evidences"]] == list(DOCUMENT_EVIDENCES.get(it["checklist_key"], ()))
        for e in it["evidences"]:
            assert e["conditions_count"] == evidence.get((it["checklist_key"], e["attribute"]), 0)
    counts = [it["unlocks_count"] for it in data["items"]]
    assert counts == sorted(counts, reverse=True)


@pytest.mark.parametrize("seed,size", [(13, 5), (1313, 25), (131313, 120)])
def test_unlock_counts_equal_sql_for_random_scheme_sets(client, db_engine, all_ids, seed, size):
    ids = random.Random(seed).sample(all_ids, size)
    data = _unlocks(client, {"scheme_ids": ids})
    assert data["basis"] == "scheme_ids" and data["scheme_count"] == size
    _check_against_sql(db_engine, ids, data)


def test_unlocks_for_profile_uses_likely_and_possibly(client, db_engine):
    profile = TN_STUDENT.model_dump(exclude_none=True, mode="json")
    data = _unlocks(client, {"profile": profile})
    ev = client.post("/api/eligibility/evaluate", json={"profile": profile}).json()
    ids = [c["scheme_id"] for c in ev["likely_eligible"] + ev["possibly_eligible"]]
    assert data["basis"] == "profile_likely_possibly"
    assert data["scheme_count"] == len(ids) > 0
    _check_against_sql(db_engine, ids, data)


def test_unlocks_needs_exactly_one_basis(client):
    assert client.post("/api/graph/unlocks", json={}).status_code == 422
    body = {"scheme_ids": ["x"], "profile": {"state": "Kerala"}}
    assert client.post("/api/graph/unlocks", json=body).status_code == 422


def test_mapping_uses_real_keys_and_attributes(db_engine):
    from app.vocab import PROFILE_FIELDS
    with db_engine.connect() as conn:
        keys = {r[0] for r in conn.execute(text(
            "SELECT DISTINCT checklist_key FROM schemesense.documents_required WHERE include_in_checklist"))}
    assert set(DOCUMENT_EVIDENCES) <= keys
    assert {a for attrs in DOCUMENT_EVIDENCES.values() for a in attrs} <= set(PROFILE_FIELDS)


# ------------------------------------------------------------------------------ subgraph
def test_subgraph_shape_and_cap(client, db_engine, all_ids):
    ids = random.Random(7).sample(all_ids, 25)
    r = client.post("/api/graph/subgraph", json={"scheme_ids": ids})
    assert r.status_code == 200, r.text
    data = r.json()
    SubgraphResponse.model_validate(data)
    assert len(data["nodes"]) <= 150
    node_ids = {n["id"] for n in data["nodes"]}
    assert {f"scheme:{s}" for s in ids} <= node_ids                 # schemes are always kept
    for e in data["edges"]:
        assert e["source"] in node_ids and e["target"] in node_ids
        if e["kind"] == "evidences":
            key, attr = e["source"].removeprefix("doc:"), e["target"].removeprefix("attr:")
            assert attr in DOCUMENT_EVIDENCES[key]
    # every scheme -> document edge is backed by an include_in_checklist row
    with db_engine.connect() as conn:
        pairs = {(r.scheme_id, r.checklist_key) for r in conn.execute(text(
            "SELECT DISTINCT scheme_id, checklist_key FROM schemesense.documents_required "
            "WHERE include_in_checklist AND scheme_id = ANY(:ids)"), {"ids": ids})}
    req_edges = {(e["source"].removeprefix("scheme:"), e["target"].removeprefix("doc:"))
                 for e in data["edges"] if e["kind"] == "requires"}
    assert req_edges <= pairs
    kept_docs = {n["key"] for n in data["nodes"] if n["type"] == "document"}
    assert req_edges == {p for p in pairs if p[1] in kept_docs}
    assert data["truncated"] == (data["total_nodes"] > len(data["nodes"]))


def test_subgraph_small_selection_is_complete(client, db_engine):
    with db_engine.connect() as conn:
        ids = [r[0] for r in conn.execute(text(
            "SELECT scheme_id FROM schemesense.documents_required WHERE include_in_checklist "
            "AND checklist_key = 'income_certificate' ORDER BY scheme_id LIMIT 2"))]
        attrs = defaultdict(set)
        for r in conn.execute(text("SELECT scheme_id, attribute FROM schemesense.scheme_conditions "
                                   "WHERE evaluation_mode = 'profile_attribute' AND scheme_id = ANY(:ids)"), {"ids": ids}):
            attrs[r.scheme_id].add(r.attribute)
    data = client.post("/api/graph/subgraph", json={"scheme_ids": ids}).json()
    assert data["truncated"] is False
    assert "doc:income_certificate" in {n["id"] for n in data["nodes"]}
    has = {(e["source"].removeprefix("scheme:"), e["target"].removeprefix("attr:"))
           for e in data["edges"] if e["kind"] == "has_condition"}
    assert has == {(s, a) for s in ids for a in attrs[s]}
