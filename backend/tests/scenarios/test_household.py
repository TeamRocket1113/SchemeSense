"""Phase 8: household profiles (CLAUDE.md rule 15, scenario 11).

Household evaluation must equal running each member's merged profile through the same engine
(CLAUDE.md section 4), both at engine level (statuses + per-condition results) and API level
(identical response bodies).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.household import HouseholdChecklistResponse, HouseholdEvaluateResponse
from app.eligibility import EligibilityEngine, load_rulebook
from app.eligibility.followup import follow_up as single_follow_up
from app.eligibility.followup import unknown_counts
from app.eligibility.models import Profile
from app.household.models import SHARED_ATTRIBUTES, Household, HouseholdMember, HouseholdShared, merge
from app.main import app
from tests.scenario_profiles import HH_FARMER, HH_GRANDPARENT, HH_STUDENT

LIKELY = {"ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED"}

SHARED = {"state": "Uttar Pradesh", "domicile": "Uttar Pradesh", "annual_family_income": 96000,
          "bpl_status": True, "rural_or_urban": "rural", "social_category": "SC"}


def _member(mid: str, label: str, relation: str, profile: Profile) -> dict[str, Any]:
    own = {k: v for k, v in profile.model_dump(exclude_none=True, mode="json").items()
           if k not in SHARED or v != SHARED[k]}
    own.pop("applicant_type", None)
    own.pop("include_non_individual", None)
    own.pop("declarations", None)
    return {"member_id": mid, "label": label, "relation": relation, **own}


SCENARIO_11 = {
    "shared": SHARED,
    "members": [
        _member("student", "Student", "child", HH_STUDENT),
        _member("farmer", "Farmer parent", "parent", HH_FARMER),
        _member("grandparent", "Grandparent", "grandparent", HH_GRANDPARENT),
    ],
}
DIRECT = {"student": HH_STUDENT, "farmer": HH_FARMER, "grandparent": HH_GRANDPARENT}


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def engine(db_engine) -> EligibilityEngine:
    return EligibilityEngine(load_rulebook(db_engine))


@pytest.fixture(scope="module")
def scenario(client) -> dict[str, Any]:
    r = client.post("/api/household/evaluate", json={"household": SCENARIO_11})
    assert r.status_code == 200, r.text
    data = r.json()
    HouseholdEvaluateResponse.model_validate(data)
    return data


def _evaluate(client, profile: Profile) -> dict[str, Any]:
    r = client.post("/api/eligibility/evaluate", json={"profile": profile.model_dump(exclude_none=True, mode="json")})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------- merge (unit)
def test_scenario_members_merge_to_the_direct_profiles():
    hh = Household.model_validate(SCENARIO_11)
    for m in hh.members:
        assert merge(hh.shared, m) == DIRECT[m.member_id]


def test_member_override_wins_and_missing_stays_missing():
    shared = HouseholdShared(state="Bihar", social_category="SC", annual_family_income=120000)
    m = HouseholdMember(member_id="a", label="A", social_category="OBC", age=30)
    p = merge(shared, m)
    assert p.social_category == "OBC"                    # member value overrides shared
    assert p.state == "Bihar" and p.annual_family_income == 120000   # inherited
    assert p.monthly_family_income is None and p.bpl_status is None  # nowhere -> stays missing
    assert p.occupation is None and p.senior_citizen is None         # no defaults, no derivation
    assert m.overrides() == ["social_category"]


def test_empty_list_in_member_is_kept_as_none_not_missing():
    p = merge(HouseholdShared(), HouseholdMember(member_id="a", label="A", occupation=[]))
    assert p.occupation == []


@pytest.mark.parametrize("bad", [
    {"members": []},
    {"members": [{"member_id": f"m{i}", "label": "x"} for i in range(9)]},
    {"members": [{"member_id": "a", "label": "x"}, {"member_id": "a", "label": "y"}]},
    {"members": [{"member_id": "a", "label": "x", "applicant_type": "business"}]},
    {"members": [{"member_id": "a", "label": "x", "aadhaar": "1234"}]},
    {"members": [{"member_id": "a b", "label": "x"}]},
    {"shared": {"age": 40}, "members": [{"member_id": "a", "label": "x"}]},
])
def test_invalid_households_are_rejected(client, bad):
    r = client.post("/api/household/evaluate", json={"household": bad})
    assert r.status_code == 422


# ------------------------------------------------------------------------------- scenario 11
def test_scenario_11_engine_level_parity(scenario, engine):
    """Per member: identical statuses and per-condition results to evaluating the merged profile."""
    for member in scenario["members"]:
        direct = engine.evaluate_all(DIRECT[member["member_id"]])
        res = member["results"]
        got = {c["scheme_id"]: c for grp in ("likely_eligible", "possibly_eligible", "not_eligible") for c in res[grp]}
        expected = {sid: r for sid, r in direct.items() if r.status != "NOT_APPLICABLE"}
        assert set(got) == set(expected)
        assert res["not_applicable_count"] == len(direct) - len(expected)
        for sid, r in expected.items():
            card = got[sid]
            assert card["status"] == r.status
            assert [c["condition_id"] for c in card["failed_conditions"]] == [c.condition_id for c in r.failed]
            assert [c["condition_id"] for c in card["unknown_conditions"]] == [c.condition_id for c in r.unknown]
            assert [(c["condition_id"], c["result"]) for c in card["failed_conditions"] + card["unknown_conditions"]] \
                == [(c.condition_id, c.result) for c in (*r.failed, *r.unknown)]


def test_scenario_11_api_level_identical_to_single_profile(scenario, client):
    for member in scenario["members"]:
        assert member["results"] == _evaluate(client, DIRECT[member["member_id"]])


def test_scenario_11_shows_per_member_results(scenario):
    by_id = {m["member_id"]: m for m in scenario["members"]}
    assert list(by_id) == ["student", "farmer", "grandparent"]
    for m in by_id.values():
        assert m["results"]["evaluated_count"] > 0
    # Each member has something to pursue, and members differ (individual attributes matter).
    likely_or_possibly = {mid: {c["scheme_id"] for g in ("likely_eligible", "possibly_eligible")
                                for c in m["results"][g]} for mid, m in by_id.items()}
    assert all(likely_or_possibly.values())
    assert likely_or_possibly["student"] != likely_or_possibly["grandparent"]


def test_combined_view_matches_member_results(scenario):
    expected: dict[str, dict[str, set[str]]] = defaultdict(lambda: {"likely_eligible": set(), "possibly_eligible": set()})
    for m in scenario["members"]:
        for grp in ("likely_eligible", "possibly_eligible"):
            for c in m["results"][grp]:
                expected[c["scheme_id"]][grp].add(m["member_id"])
    got = {row["scheme_id"]: {g: {x["member_id"] for x in row[g]} for g in ("likely_eligible", "possibly_eligible")}
           for row in scenario["combined"]}
    assert got == dict(expected)
    keys = [(-len(r["likely_eligible"]), -len(r["possibly_eligible"]), r["scheme_name"]) for r in scenario["combined"]]
    assert keys == sorted(keys)


def test_household_disclaimer_present(scenario):
    assert scenario["disclaimers"]["household"] == ("Each member is checked separately; schemes may have "
                                                    "additional family-level rules not captured here.")
    assert "results" in scenario["disclaimers"] and "privacy" in scenario["disclaimers"]


# ------------------------------------------------------------------------------- follow-up
def test_household_follow_up_counts_possibly_eligible_pairs(scenario, engine):
    """The asked attribute is the one unknown in the most POSSIBLY_ELIGIBLE (member, scheme) pairs."""
    per_member = {mid: unknown_counts(engine.evaluate_all(p)) for mid, p in DIRECT.items()}
    expected: dict[tuple[str | None, str], int] = defaultdict(int)
    for mid, cnt in per_member.items():
        prof = DIRECT[mid].to_engine_dict()
        for attr, n in cnt.items():
            if attr in Profile.model_fields and prof.get(attr) is None:
                expected[(None if attr in SHARED_ATTRIBUTES else mid, attr)] += n
    fu = scenario["follow_up"]
    q = fu["question"]
    assert q is not None and not fu["done"]
    assert q["resolves_count"] == max(expected.values())
    assert expected[(q["member_id"], q["attribute"])] == q["resolves_count"]
    for row in fu["ranking"]:
        assert expected[(row["member_id"], row["attribute"])] == row["count"]
        assert (row["level"] == "shared") == (row["member_id"] is None) == (row["attribute"] in SHARED_ATTRIBUTES)
    if q["level"] == "member":
        assert q["member_label"] == {m["member_id"]: m["label"] for m in SCENARIO_11["members"]}[q["member_id"]]


def test_shared_question_is_asked_once_for_the_household(client):
    hh = {"shared": {"state": "Tamil Nadu"},
          "members": [{"member_id": "a", "label": "A", "age": 20, "student_status": True},
                      {"member_id": "b", "label": "B", "age": 50}]}
    data = client.post("/api/household/evaluate", json={"household": hh}).json()
    ranking = data["follow_up"]["ranking"]
    shared_rows = [r for r in ranking if r["attribute"] in SHARED_ATTRIBUTES]
    assert shared_rows, "with no income or category, a shared attribute should rank"
    assert all(r["level"] == "shared" and r["member_id"] is None for r in shared_rows)
    assert len({r["attribute"] for r in shared_rows}) == len(shared_rows)


def test_single_member_household_asks_the_single_profile_question(client, engine):
    hh = {"shared": {"state": "Kerala"}, "members": [{"member_id": "me", "label": "Me", "age": 24}]}
    data = client.post("/api/household/evaluate", json={"household": hh}).json()
    single = single_follow_up(engine, Profile(state="Kerala", age=24).to_engine_dict())
    assert data["follow_up"]["question"]["attribute"] == single["question"]["attribute"]
    assert data["follow_up"]["question"]["resolves_count"] == single["question"]["resolves_count"]


def test_skipped_question_is_not_repeated(client, scenario):
    q = scenario["follow_up"]["question"]
    body = {"household": SCENARIO_11, "skipped": [{"attribute": q["attribute"], "member_id": q["member_id"]}]}
    data = client.post("/api/household/evaluate", json=body).json()
    nq = data["follow_up"]["question"]
    assert (nq["attribute"], nq["member_id"]) != (q["attribute"], q["member_id"])


def test_skipped_level_must_match_attribute(client):
    body = {"household": SCENARIO_11, "skipped": [{"attribute": "state", "member_id": "student"}]}
    assert client.post("/api/household/evaluate", json=body).status_code == 422


# ------------------------------------------------------------------------------- override
def test_shared_attribute_overridden_by_member_uses_member_value(client, engine):
    hh = {"shared": {"state": "Uttar Pradesh", "social_category": "SC", "annual_family_income": 90000},
          "members": [{"member_id": "x", "label": "X", "age": 30, "social_category": "OBC"},
                      {"member_id": "y", "label": "Y", "age": 30}]}
    data = client.post("/api/household/evaluate", json={"household": hh}).json()
    x, y = data["members"]
    assert x["overridden_shared"] == ["social_category"] and y["overridden_shared"] == []
    obc = Profile(state="Uttar Pradesh", social_category="OBC", annual_family_income=90000, age=30)
    sc = obc.model_copy(update={"social_category": "SC"})
    assert x["results"] == _evaluate(client, obc)
    assert y["results"] == _evaluate(client, sc)
    rows = [c for g in ("not_eligible", "possibly_eligible") for card in x["results"][g]
            for c in card["failed_conditions"] + card["unknown_conditions"]
            if c["attribute"] == "social_category" and c["evaluation_mode"] == "profile_attribute"]
    assert rows and all(c["user_value"] == "OBC" for c in rows)


# ------------------------------------------------------------------------------- checklist
@pytest.fixture(scope="module")
def selections(scenario) -> list[dict[str, str]]:
    out = []
    for m in scenario["members"]:
        cards = m["results"]["likely_eligible"][:4] + m["results"]["possibly_eligible"][:4]
        out += [{"member_id": m["member_id"], "scheme_id": c["scheme_id"]} for c in cards]
    # one scheme pursued by two members (a shared scheme must appear once, with both members)
    shared_rows = [r for r in scenario["combined"] if len(r["likely_eligible"]) + len(r["possibly_eligible"]) >= 2]
    assert shared_rows
    row = shared_rows[0]
    for x in row["likely_eligible"] + row["possibly_eligible"]:
        out.append({"member_id": x["member_id"], "scheme_id": row["scheme_id"]})
    return out


def test_scenario_11_merged_checklist(client, db_engine, selections):
    r = client.post("/api/household/checklist", json={"selections": selections})
    assert r.status_code == 200, r.text
    data = r.json()
    HouseholdChecklistResponse.model_validate(data)
    keys = [i["checklist_key"] for i in data["items"]]
    assert keys and len(keys) == len(set(keys))                     # no duplicate keys

    pairs = {(s["member_id"], s["scheme_id"]) for s in selections}
    scheme_ids = sorted({sid for _, sid in pairs})
    with db_engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT DISTINCT checklist_key, scheme_id FROM schemesense.documents_required "
            "WHERE include_in_checklist AND scheme_id = ANY(:ids)"), {"ids": scheme_ids}).all()
    expected: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for key, sid in rows:
        expected[key] |= {(mid, s) for mid, s in pairs if s == sid}
    got = {i["checklist_key"]: {(p["member_id"], p["scheme_id"]) for p in i["needed_by"]} for i in data["items"]}
    assert got == dict(expected)                                     # every member + scheme pair kept
    for i in data["items"]:
        assert i["member_ids"] == list(dict.fromkeys(p["member_id"] for p in i["needed_by"]))
        for rb in i["required_by"]:
            assert set(rb["member_ids"]) == {mid for mid, s in pairs if s == rb["scheme_id"]}
    assert {s["scheme_id"] for s in data["schemes"]} == set(scheme_ids)
    assert data["disclaimers"]["household"].startswith("Each member is checked separately")


def test_household_checklist_unknown_scheme_is_404(client):
    r = client.post("/api/household/checklist", json={"selections": [{"member_id": "a", "scheme_id": "nope"}]})
    assert r.status_code == 404
