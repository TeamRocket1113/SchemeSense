"""Phase 9, scenario 12: scholarship combination check (CLAUDE.md rule 16).

Fixture schemes (shipped snapshot; every precondition is re-checked against the database):
  CLAUSE   63639d0c4f88ef7bd027632d  self-declaration "will not hold any other scholarship/stipend",
                                     monthly ₹230 to ₹1,200
  MONTHLY1 6305f35b6948aeaac722e491  CBSE Merit Scholarship for Single Girl Child, ₹1,000 monthly, no clause
  MONTHLY2 630795f26d6f22e98ef0466f  Emeritus Fellowship, ₹31,000 monthly, no clause
  ANNUAL   629052870039428bff394905  Pragati Scholarship (Technical Degree), ₹50,000 annual, no clause
  NO_AMT   62959a02b958ab1c5e80d4ff  Women Scientist Scheme-A, no stated amount, no clause
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.scholarships import CombinationResponse
from app.main import app
from app.scholarships.combination import COMBINED_LABEL, NOT_STATED

CLAUSE = "63639d0c4f88ef7bd027632d"
CLAUSE_CONDITION = "63639d0c4f88ef7bd027632d-c018"
MONTHLY1 = "6305f35b6948aeaac722e491"
MONTHLY2 = "630795f26d6f22e98ef0466f"
ANNUAL = "629052870039428bff394905"
NO_AMT = "62959a02b958ab1c5e80d4ff"

VERDICT_WORDS = ("allowed", "forbidden", "not permitted", "permitted", "compatible", "incompatible", "conflict-free")


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


def _post(client, ids: list[str]) -> dict[str, Any]:
    r = client.post("/api/scholarships/combination", json={"scheme_ids": ids})
    assert r.status_code == 200, r.text
    data = r.json()
    CombinationResponse.model_validate(data)
    return data


def _no_verdict(data: dict[str, Any]) -> None:
    for w in data["warnings"]:
        assert set(w) == {"scheme_with_clause", "other_schemes", "clause_type", "benefit_values", "clause_text",
                          "condition_id", "source_section_id", "anchor", "official_info_url", "message"}
        generated = w["message"].replace(w["clause_text"], "")   # the quoted source text may say anything
        assert not any(v in generated.lower() for v in VERDICT_WORDS), w["message"]


# ------------------------------------------------------------------------------ conflict
def test_no_other_scholarship_clause_warns_with_exact_source(client, db_engine):
    with db_engine.connect() as conn:
        row = conn.execute(text(
            "SELECT original_source_sentence, source_section_id, evaluation_mode FROM schemesense.scheme_conditions "
            "WHERE condition_id = :c"), {"c": CLAUSE_CONDITION}).one()
        official = conn.execute(text("SELECT official_info_url FROM schemesense.schemes WHERE scheme_id = :s"),
                                {"s": CLAUSE}).scalar_one()
    data = _post(client, [CLAUSE, MONTHLY1])
    assert data["scholarship_ids"] == [CLAUSE, MONTHLY1]
    hits = [w for w in data["warnings"] if w["condition_id"] == CLAUSE_CONDITION]
    assert len(hits) == 1
    w = hits[0]
    assert w["scheme_with_clause"]["scheme_id"] == CLAUSE
    assert [o["scheme_id"] for o in w["other_schemes"]] == [MONTHLY1]
    assert w["clause_text"] == row.original_source_sentence          # verbatim, not paraphrased
    assert w["source_section_id"] == row.source_section_id == f"{CLAUSE}-elig-03"
    assert w["official_info_url"] == official                       # rule 11: from the database
    assert w["clause_type"] == "source_sentence"
    assert row.original_source_sentence in w["message"]
    # the scheme without a clause raises no warning of its own
    assert all(w["scheme_with_clause"]["scheme_id"] == CLAUSE for w in data["warnings"])
    _no_verdict(data)


def test_conflicting_schemes_are_never_combined(client):
    data = _post(client, [CLAUSE, MONTHLY1])
    # both state monthly amounts, but a warning involves them: no combined total
    assert data["combined"] == []
    assert set(data["combined_excluded_scheme_ids"]) == {CLAUSE, MONTHLY1}
    clause_est = next(e for e in data["estimates"] if e["scheme_id"] == CLAUSE)
    (rng,) = clause_est["ranges"]
    assert (rng["frequency"], rng["min"], rng["max"], rng["label"]) == ("monthly", 230, 1200, "estimate")
    assert rng["text"] == "₹230 to ₹1,200 per month"
    assert rng["sources"][0]["original_source_sentence"]


def test_single_scholarship_gets_no_warning(client):
    data = _post(client, [CLAUSE])
    assert data["warnings"] == []


def test_structured_existing_benefits_clause(client, db_engine):
    with db_engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT c.condition_id, c.scheme_id, c.original_source_sentence, c.source_section_id "
            "FROM schemesense.scheme_conditions c JOIN schemesense.schemes s USING (scheme_id) "
            "WHERE c.attribute = 'existing_benefits' AND c.operator = 'not_in' "
            "AND c.comparison_value ? 'other_scholarship' AND s.scheme_name ILIKE '%scholarship%' "
            "ORDER BY c.scheme_id LIMIT 1")).one()
    data = _post(client, [rows.scheme_id, MONTHLY1])
    w = next(w for w in data["warnings"] if w["condition_id"] == rows.condition_id)
    assert w["clause_type"] == "existing_benefits_not_in"
    assert w["benefit_values"] == ["other_scholarship"]
    assert (w["clause_text"], w["source_section_id"]) == (rows.original_source_sentence, rows.source_section_id)
    _no_verdict(data)


# ------------------------------------------------------------------------------ estimates
def test_amounts_never_summed_across_frequencies(client):
    data = _post(client, [MONTHLY1, MONTHLY2, ANNUAL, NO_AMT])
    assert data["warnings"] == []
    est = {e["scheme_id"]: e for e in data["estimates"]}
    assert [(r["frequency"], r["min"], r["max"]) for r in est[MONTHLY1]["ranges"]] == [("monthly", 1000, 1000)]
    assert [(r["frequency"], r["min"], r["max"]) for r in est[ANNUAL]["ranges"]] == [("annual", 50000, 50000)]
    # only the two monthly schemes are combined; the annual one is alone at its frequency
    (combined,) = data["combined"]
    assert combined["frequency"] == "monthly"
    assert combined["label"] == COMBINED_LABEL == "Estimated combined range (derived)"
    assert sorted(combined["scheme_ids"]) == sorted([MONTHLY1, MONTHLY2])
    assert (combined["min"], combined["max"]) == (32000, 32000)
    assert combined["text"] == "₹32,000 per month"
    for c in data["combined"]:
        freqs = {r["frequency"] for sid in c["scheme_ids"] for r in est[sid]["ranges"] if r["frequency"]}
        assert freqs == {c["frequency"]}
    assert data["disclaimers"]["estimate"] == ("Amounts are estimates based on figures stated in the scheme text; "
                                               "actual amounts may differ.")


def test_absent_amount_is_not_stated(client, db_engine):
    with db_engine.connect() as conn:
        n = conn.execute(text(
            "SELECT count(*) FROM schemesense.scheme_benefits WHERE scheme_id = :s AND "
            "(amount IS NOT NULL OR minimum_amount IS NOT NULL OR maximum_amount IS NOT NULL)"), {"s": NO_AMT}).scalar_one()
    assert n == 0
    data = _post(client, [NO_AMT, MONTHLY1])
    e = next(e for e in data["estimates"] if e["scheme_id"] == NO_AMT)
    assert e["amount_stated"] is False
    assert e["amount_note"] == NOT_STATED == "Amount not stated in the source"
    assert e["ranges"] == []
    assert data["combined"] == []          # one scheme with a monthly amount is not a combination


def test_estimates_use_only_stated_values(client, db_engine):
    """Every range bound is one of the scheme's stored amount fields; nothing is filled in."""
    with db_engine.connect() as conn:
        ids = [r[0] for r in conn.execute(text(
            "SELECT DISTINCT scheme_id FROM schemesense.scheme_benefits WHERE minimum_amount IS NOT NULL "
            "OR maximum_amount IS NOT NULL ORDER BY scheme_id LIMIT 40"))]
        stored: dict[str, set[float]] = {}
        for r in conn.execute(text(
                "SELECT scheme_id, amount, minimum_amount, maximum_amount FROM schemesense.scheme_benefits "
                "WHERE scheme_id = ANY(:ids)"), {"ids": ids}):
            stored.setdefault(r.scheme_id, set()).update(float(v) for v in r[1:] if v is not None)
    data = _post(client, ids)
    assert data["estimates"], "expected some scholarships among the sample"
    for e in data["estimates"]:
        for r in e["ranges"]:
            for bound in (r["min"], r["max"]):
                assert bound is None or bound in stored[e["scheme_id"]]


def test_non_scholarships_are_listed_apart(client, db_engine):
    with db_engine.connect() as conn:
        other = conn.execute(text(
            "SELECT s.scheme_id FROM schemesense.schemes s WHERE s.scheme_name !~* "
            "'scholarship|fellowship|freeship|stipend' AND coalesce(s.tags, '') !~* "
            "'scholarship|fellowship|freeship|stipend' AND NOT EXISTS (SELECT 1 FROM "
            "schemesense.scheme_categories c WHERE c.scheme_id = s.scheme_id AND c.mapping_type = 'category' "
            "AND c.value_normalized = 'education_learning') ORDER BY s.scheme_id LIMIT 1")).scalar_one()
    data = _post(client, [CLAUSE, other])
    assert data["non_scholarship_ids"] == [other]
    assert data["warnings"] == []          # only one scholarship selected


def test_unknown_scheme_is_404(client):
    r = client.post("/api/scholarships/combination", json={"scheme_ids": ["nope"]})
    assert r.status_code == 404
