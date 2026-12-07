"""Phase 3 API tests: CLAUDE.md section 4 scenarios 1, 2, 3 and 8, plus request validation.

Anchor scheme for the income scenarios: PM-USP Central Sector Scholarship (62f086cf0d19ad9bf55aaf8a),
a Central scheme whose one structured income rule is annual_family_income <= 4,50,000 INR. Its rule
text and section id are read from the database, never retyped.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.eligibility import EvaluateResponse, ExplainResponse
from app.eligibility import EligibilityEngine, load_rulebook
from app.eligibility.logic import tri_and
from app.main import app
from tests.scenario_profiles import TN_STUDENT, TN_STUDENT_HIGH_INCOME, TN_STUDENT_NO_INCOME

PM_USP = "62f086cf0d19ad9bf55aaf8a"
PM_USP_INCOME = "62f086cf0d19ad9bf55aaf8a-c004"
BUSINESS_SCHEME = "638edac4657b8af471a32b5d"  # AICTE infrastructure grant: institutions, not individuals

CARD_FIELDS = {
    "scheme_id", "slug", "scheme_name", "state", "level", "categories", "benefit_types", "status", "display_label",
    "verification_status", "no_rules_extracted", "reason", "failed_conditions", "unknown_conditions",
    "counts", "apply_url", "official_info_url", "deadline_note",
}
CONDITION_FIELDS = {
    "condition_id", "group_id", "attribute", "attribute_label", "operator", "requirement", "unit",
    "requirement_text", "user_value", "user_value_text", "result", "result_label", "note", "reason_text",
    "is_mandatory", "is_exclusion", "evaluation_mode", "question_text", "original_source_sentence",
    "source_section_id", "extraction_confidence", "verification_status", "line",
}
LIKELY = {"ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED"}


# ------------------------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def engine(db_engine) -> EligibilityEngine:
    return EligibilityEngine(load_rulebook(db_engine))


def body(profile) -> dict[str, Any]:
    return {"profile": profile.model_dump(exclude_none=True, mode="json")}


def evaluate(client, profile, filters=None) -> dict[str, Any]:
    payload = body(profile)
    if filters is not None:
        payload["filters"] = filters
    r = client.post("/api/eligibility/evaluate", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    EvaluateResponse.model_validate(data)  # the documented shape is the real shape
    return data


def explain(client, scheme_id, profile) -> dict[str, Any]:
    r = client.post(f"/api/eligibility/explain/{scheme_id}", json=body(profile))
    assert r.status_code == 200, r.text
    data = r.json()
    ExplainResponse.model_validate(data)
    return data


def all_cards(data) -> list[dict]:
    return data["likely_eligible"] + data["possibly_eligible"] + data["not_eligible"]


def find_card(data, scheme_id) -> dict | None:
    return next((c for c in all_cards(data) if c["scheme_id"] == scheme_id), None)


def tree_conditions(node) -> list[dict]:
    out = list(node["conditions"])
    for ch in node["children"]:
        out += tree_conditions(ch)
    return out


@pytest.fixture(scope="module")
def income_rule(db_engine) -> dict[str, Any]:
    with db_engine.connect() as conn:
        row = conn.execute(text(
            "SELECT attribute, operator, comparison_value, unit, original_source_sentence, source_section_id, "
            "extraction_confidence, verification_status::text AS verification_status "
            "FROM schemesense.scheme_conditions WHERE condition_id = :c"), {"c": PM_USP_INCOME}).one()
    rule = dict(row._mapping)
    # Precondition for the fixed expected strings below; fails loudly if the data changes.
    assert (rule["attribute"], rule["operator"], rule["comparison_value"], rule["unit"]) == \
        ("annual_family_income", "less_than_or_equal", 450000.0, "INR")
    return rule


# ---------------------------------------------------------------------------- scenario 1
def test_scenario_1_tn_student_evaluated_condition_by_condition(client, engine, db_engine):
    data = evaluate(client, TN_STUDENT)

    # Every Tamil Nadu + Central scheme is evaluated (direct DB count), and nothing is lost.
    with db_engine.connect() as conn:
        n_db = conn.execute(text(
            "SELECT count(*) FROM schemesense.schemes WHERE state IN ('Tamil Nadu', 'Pan India')")).scalar_one()
    assert data["evaluated_count"] == n_db
    t = data["totals"]
    assert t == {"likely_eligible": len(data["likely_eligible"]), "possibly_eligible": len(data["possibly_eligible"]),
                 "not_eligible": len(data["not_eligible"]), "not_applicable": data["not_applicable_count"]}
    assert sum(t.values()) == n_db
    assert t["likely_eligible"] > 0 and t["possibly_eligible"] > 0 and t["not_eligible"] > 0

    # API statuses are exactly the engine's.
    expected = engine.evaluate_all(TN_STUDENT)
    for card in all_cards(data):
        r = expected[card["scheme_id"]]
        assert card["status"] == r.status
        assert [c["condition_id"] for c in card["failed_conditions"]] == [c.condition_id for c in r.failed]
        assert [c["condition_id"] for c in card["unknown_conditions"]] == [c.condition_id for c in r.unknown]
    assert data["not_applicable_count"] == sum(r.status == "NOT_APPLICABLE" for r in expected.values())

    # Groups, labels, and the sort order.
    assert all(c["status"] in LIKELY for c in data["likely_eligible"])
    assert all(c["display_label"] == "Likely eligible — verification required"
               for c in data["likely_eligible"])  # every scheme is UNVERIFIED (rule 2)
    assert all(c["status"] == "POSSIBLY_ELIGIBLE" for c in data["possibly_eligible"])
    assert all(c["status"] == "NOT_ELIGIBLE" and c["display_label"] == "Not eligible" and c["failed_conditions"]
               for c in data["not_eligible"])
    n_unknown = [len(c["unknown_conditions"]) for c in data["possibly_eligible"]]
    n_failed = [len(c["failed_conditions"]) for c in data["not_eligible"]]
    assert n_unknown == sorted(n_unknown) and n_failed == sorted(n_failed)

    for card in all_cards(data):
        assert set(card) == CARD_FIELDS  # no percentage score anywhere (rule 1)
        assert set(card["counts"]) == {"pass", "fail", "unknown"}
        if card["status"] == "POSSIBLY_ELIGIBLE":
            assert card["unknown_conditions"] or card["no_rules_extracted"]
        for cond in card["failed_conditions"] + card["unknown_conditions"]:
            assert set(cond) == CONDITION_FIELDS
            assert cond["is_mandatory"] is True
            assert cond["original_source_sentence"] and cond["line"]
            assert cond["verification_status"] and 0 <= cond["extraction_confidence"] <= 1

    # Condition-by-condition for one scheme: every applicable condition is in the tree, once,
    # with the profile value it was checked against.
    ex = explain(client, PM_USP, TN_STUDENT)
    rows = [c for root in ex["roots"] for c in tree_conditions(root)]
    assert [c["condition_id"] for c in rows] == [c.condition_id for c in engine.evaluate(PM_USP, TN_STUDENT).trace]
    by_id = {c["condition_id"]: c for c in rows}
    course = by_id["62f086cf0d19ad9bf55aaf8a-c002"]
    assert (course["result"], course["user_value"]) == ("PASS", "undergraduate")
    assert course["line"] == "Current course level must be Undergraduate — you entered Undergraduate → Passes"
    income = by_id[PM_USP_INCOME]
    assert (income["result"], income["user_value_text"]) == ("PASS", "₹1,80,000")
    assert ex["scheme"]["status"] == "POSSIBLY_ELIGIBLE"  # self-declarations are still unanswered
    assert {c["condition_id"] for c in ex["self_declarations"]} == \
        {c["condition_id"] for c in rows if c["evaluation_mode"] == "self_declaration"}
    for sd in ex["self_declarations"]:
        assert sd["question_text"] == sd["original_source_sentence"]
        assert sd["result"] == "UNKNOWN"
    assert ex["disclaimers"]["results"].startswith("Results are guidance, not a decision.")


def test_scenario_1_explain_tree_matches_engine_for_every_scheme(client, engine):
    """Group results in the tree are the engine's own; the roots combine to the scheme decision."""
    data = evaluate(client, TN_STUDENT)
    for card in data["likely_eligible"] + data["possibly_eligible"] + data["not_eligible"][:60]:
        ex = explain(client, card["scheme_id"], TN_STUDENT)
        assert ex["scheme"]["status"] == card["status"]
        r = engine.evaluate(card["scheme_id"], TN_STUDENT)
        assert sorted(c["condition_id"] for root in ex["roots"] for c in tree_conditions(root)) == \
            sorted(c.condition_id for c in r.trace)
        if not r.no_rules_extracted:
            assert tri_and(root["result"] for root in ex["roots"]) == r.logic_result


# ---------------------------------------------------------------------------- scenario 2
def test_scenario_2_income_failure_shows_limit_value_fail_and_source(client, income_rule):
    data = evaluate(client, TN_STUDENT_HIGH_INCOME)
    card = find_card(data, PM_USP)
    assert card is not None and card["status"] == "NOT_ELIGIBLE" and card["display_label"] == "Not eligible"
    assert card in data["not_eligible"]
    assert [c["condition_id"] for c in card["failed_conditions"]] == [PM_USP_INCOME]

    row = card["failed_conditions"][0]
    assert row["attribute"] == "annual_family_income"
    assert row["attribute_label"] == "Annual family income"
    assert row["operator"] == "less_than_or_equal"
    assert row["requirement"] == 450000.0 and row["unit"] == "INR"
    assert row["requirement_text"] == "at most ₹4,50,000"
    assert row["user_value"] == 1200000.0 and row["user_value_text"] == "₹12,00,000"
    assert row["result"] == "FAIL" and row["result_label"] == "✕ Fail"
    assert row["original_source_sentence"] == income_rule["original_source_sentence"]
    assert "₹4,50,000" in row["original_source_sentence"]
    assert row["source_section_id"] == income_rule["source_section_id"] == "62f086cf0d19ad9bf55aaf8a-elig-01"
    assert row["extraction_confidence"] == float(income_rule["extraction_confidence"])
    assert row["verification_status"] == income_rule["verification_status"] == "UNVERIFIED"
    assert row["line"] == "Annual family income must be at most ₹4,50,000 — you entered ₹12,00,000 → Fails"

    # The same row in the explanation tree, inside a failing root.
    ex = explain(client, PM_USP, TN_STUDENT_HIGH_INCOME)
    assert ex["scheme"]["status"] == "NOT_ELIGIBLE"
    root = ex["roots"][0]
    assert root["result"] == "FAIL" and root["operator"] == "AND"
    tree_row = next(c for c in tree_conditions(root) if c["condition_id"] == PM_USP_INCOME)
    assert tree_row == row


# ---------------------------------------------------------------------------- scenario 3
def test_scenario_3_missing_income_is_unknown_never_pass(client, engine):
    data = evaluate(client, TN_STUDENT_NO_INCOME)
    card = find_card(data, PM_USP)
    assert card["status"] == "POSSIBLY_ELIGIBLE" and card["display_label"] == "Possibly eligible"
    row = next(c for c in card["unknown_conditions"] if c["condition_id"] == PM_USP_INCOME)
    assert row["result"] == "UNKNOWN" and row["result_label"] == "? Unknown"
    assert row["user_value"] is None and row["user_value_text"] is None
    assert row["reason_text"] == "not provided"
    assert row["line"] == "Annual family income must be at most ₹4,50,000 — not provided → Unknown"
    assert all(c["condition_id"] != PM_USP_INCOME for c in card["failed_conditions"])

    # Across every scheme: an income rule never passes or fails without an income value.
    for c in all_cards(data):
        for cond in c["failed_conditions"] + c["unknown_conditions"]:
            if cond["attribute"] == "annual_family_income":
                assert cond["result"] == "UNKNOWN"
    for r in engine.evaluate_all(TN_STUDENT_NO_INCOME).values():
        assert all(t.result == "UNKNOWN" for t in r.trace if t.attribute == "annual_family_income")

    # Every scheme that rejects the high-income student only for income is, without the income,
    # still undecided: never promoted to likely eligible.
    high = engine.evaluate_all(TN_STUDENT_HIGH_INCOME)
    only_income = [sid for sid, r in high.items()
                   if r.status == "NOT_ELIGIBLE" and {c.attribute for c in r.failed} == {"annual_family_income"}]
    assert PM_USP in only_income
    statuses = {c["scheme_id"]: c["status"] for c in all_cards(data)}
    for sid in only_income:
        assert statuses[sid] not in LIKELY


# ---------------------------------------------------------------------------- scenario 8
def test_scenario_8_business_scheme_not_shown_to_individuals_by_default(client, db_engine):
    with db_engine.connect() as conn:
        non_individual = set(conn.execute(text(
            "SELECT scheme_id FROM schemesense.schemes WHERE NOT evaluate_for_individual_profile "
            "AND state IN ('Tamil Nadu', 'Pan India')")).scalars())
    assert BUSINESS_SCHEME in non_individual

    data = evaluate(client, TN_STUDENT)
    shown = {c["scheme_id"] for c in all_cards(data)}
    assert shown.isdisjoint(non_individual)
    assert data["not_applicable_count"] >= len(non_individual)

    ex = explain(client, BUSINESS_SCHEME, TN_STUDENT)
    assert ex["scheme"]["status"] == "NOT_APPLICABLE"
    assert ex["scheme"]["reason"] == "scheme targets non-individual applicants"
    assert ex["roots"] == [] and ex["scheme"]["failed_conditions"] == []

    # The labelled toggle: the scheme is then evaluated for the applicant's own type, never
    # shown as eligible on the strength of business rules.
    toggled = evaluate(client, TN_STUDENT, filters={"include_non_individual": True})
    assert toggled["not_applicable_count"] < data["not_applicable_count"]
    ex2 = explain(client, BUSINESS_SCHEME, TN_STUDENT.model_copy(update={"include_non_individual": True}))
    assert ex2["scheme"]["reason"] != "scheme targets non-individual applicants"
    for card in all_cards(toggled):
        if card["scheme_id"] in non_individual:
            assert card["status"] != "ELIGIBLE"


# ------------------------------------------------------------------------- filters, errors
def test_filters_narrow_the_evaluated_set(client):
    data = evaluate(client, TN_STUDENT, filters={"level": "Central", "categories": ["Education & Learning"]})
    assert data["evaluated_count"] > 0
    for card in all_cards(data):
        assert card["level"] == "Central" and "Education & Learning" in card["categories"]
    by_slug = evaluate(client, TN_STUDENT, filters={"level": "Central", "categories": ["education_learning"]})
    assert by_slug["totals"] == data["totals"]


def test_deadline_note_only_when_text_mentions_a_date(client, db_engine):
    data = evaluate(client, TN_STUDENT)
    with db_engine.connect() as conn:
        mentions = dict(conn.execute(text(
            "SELECT scheme_id, coalesce(application_text_mentions_date, false) FROM schemesense.schemes")).all())
    for card in all_cards(data):
        expected = "Check the official page for dates" if mentions[card["scheme_id"]] else None
        assert card["deadline_note"] == expected


def test_benefit_types_come_from_scheme_benefits(client, db_engine):
    data = evaluate(client, TN_STUDENT)
    with db_engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT scheme_id, benefit_type FROM schemesense.scheme_benefits ORDER BY scheme_id, benefit_order")).all()
    expected: dict[str, list[str]] = {}
    for sid, btype in rows:
        if btype and btype not in expected.setdefault(sid, []):
            expected[sid].append(btype)
    for card in all_cards(data):
        assert card["benefit_types"] == expected.get(card["scheme_id"], [])


def test_profile_only_in_body_and_validated(client):
    assert client.get(f"/api/eligibility/explain/{PM_USP}").status_code == 405
    r = client.post("/api/eligibility/evaluate", json={"profile": {"aadhaar": "1234"}})
    assert r.status_code == 422
    r = client.post("/api/eligibility/evaluate", json={"profile": {"state": "Atlantis"}})
    assert r.status_code == 422
    r = client.post("/api/eligibility/evaluate", json={"profile": {}, "filters": {"categories": ["nope"]}})
    assert r.status_code == 422
    r = client.post("/api/eligibility/explain/does-not-exist", json={"profile": {}})
    assert r.status_code == 404
