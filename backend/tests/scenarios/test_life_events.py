"""Phase 8: life-event entry points (CLAUDE.md rule 18, scenario 14).

A life event pre-fills fields that are shown and editable; results with the pre-filled profile
equal those of the same profile typed manually, and applying an event never evaluates anything.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import life_events
from app.api.life_events import ApplyResponse, LifeEventOut
from app.config import get_settings
from app.eligibility.engine import EligibilityEngine
from app.eligibility.models import Profile
from app.main import app
from app.vocab import LIST_ATTRIBUTES, PROFILE_FIELDS
from tests import scenario_profiles as sp

DATA_DICTIONARY = get_settings().data_dir / "DATA_DICTIONARY.md"

# CLAUDE.md rule 18, event by event.
RULE_18 = {
    "starting_college": {"student_status": True, "current_course_level": "undergraduate"},
    "expecting_baby": {"pregnant_or_lactating": True},
    "starting_business": {"applicant_type": "business"},
    "farming": {"occupation": ["farmer"]},
    "turning_60": {"senior_citizen": True},   # proposed (editable), never derived from age (PLAN D5)
    "lost_parent": {},
    "got_married": {"marital_status": "married"},
    "person_with_disability": {"disability": True},
    "lost_job": {"employment_status": ["unemployed"]},
}
RULE_18_PROMPTS = {"turning_60": "age", "lost_parent": "orphan_status", "person_with_disability": "disability_percentage"}
RULE_18_FILTERS = {
    "starting_college": {"education_learning"},
    "expecting_baby": {"health_wellness", "women_and_child"},
    "starting_business": {"business_entrepreneurship"},
    "farming": {"agriculture_rural_environment"},
    "turning_60": {"social_welfare_empowerment"},
}

# Scenario 14: (event, starting profile typed by the user, the same final profile typed manually)
SCENARIO_14 = [
    ("starting_college", Profile(state="Kerala"), sp.STARTING_COLLEGE),
    ("expecting_baby", Profile(state="Bihar", gender="female"), sp.EXPECTING_BABY),
    ("starting_business", Profile(state="Gujarat"), sp.STARTING_BUSINESS),
    ("farming", Profile(state="Maharashtra"), sp.FARMING),
    ("lost_job", Profile(state="Karnataka"), sp.LOST_JOB),
    ("person_with_disability", Profile(state="Delhi", disability_percentage=45), sp.PERSON_WITH_DISABILITY),
    ("got_married", Profile(state="Rajasthan", gender="female", age=24),
     Profile(state="Rajasthan", gender="female", age=24, marital_status="married")),
    ("turning_60", Profile(state="Punjab", age=60), Profile(state="Punjab", age=60, senior_citizen=True)),
    ("lost_parent", Profile(state="Odisha", age=16), Profile(state="Odisha", age=16)),
]


@pytest.fixture(scope="module")
def client(db_engine):
    with TestClient(app) as c:
        yield c


def _dump(p: Profile) -> dict[str, Any]:
    return p.model_dump(exclude_none=True, mode="json")


def _apply(client, event_id: str, profile: Profile) -> dict[str, Any]:
    r = client.post(f"/api/life-events/{event_id}/apply", json={"profile": _dump(profile)})
    assert r.status_code == 200, r.text
    data = r.json()
    ApplyResponse.model_validate(data)
    return data


def _evaluate(client, profile: dict[str, Any], filters: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"profile": profile}
    if filters:
        body["filters"] = filters
    r = client.post("/api/eligibility/evaluate", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------------------- registry
def test_registry_covers_rule_18():
    assert set(RULE_18) <= set(life_events.BY_ID)
    for eid, expected in RULE_18.items():
        e = life_events.BY_ID[eid]
        got = {**e.prefill, **{k: list(v) for k, v in e.add_to_lists.items()}}
        assert got == expected, eid
    for eid, attr in RULE_18_PROMPTS.items():
        assert attr in life_events.BY_ID[eid].prompts
    for eid, cats in RULE_18_FILTERS.items():
        assert cats <= set(life_events.BY_ID[eid].categories)


def test_registry_values_use_the_vocabulary():
    dictionary = DATA_DICTIONARY.read_text(encoding="utf-8")
    for e in life_events.LIFE_EVENTS:
        Profile.model_validate({**e.prefill, **{k: list(v) for k, v in e.add_to_lists.items()}})
        assert set(e.add_to_lists) <= LIST_ATTRIBUTES
        assert all(a in PROFILE_FIELDS for a in e.prompts), e.id
        for attr, value in [*e.prefill.items(), *((k, list(v)) for k, v in e.add_to_lists.items())]:
            if attr == "applicant_type":
                assert re.search(rf"\b{value}\b", dictionary)
                continue
            assert f"`{attr}`" in dictionary, attr
            for v in (value if isinstance(value, list) else [value]):
                if isinstance(v, str):
                    assert re.search(rf"\b{v}\b", dictionary), (attr, v)


def test_registry_categories_exist(db_engine):
    with db_engine.connect() as conn:
        values = set(conn.execute(text(
            "SELECT DISTINCT value_normalized FROM schemesense.scheme_categories WHERE mapping_type = 'category'")).scalars())
    for e in life_events.LIFE_EVENTS:
        assert set(e.categories) <= values, e.id
        assert e.level in (None, "Central", "State/UT")


def test_list_endpoint(client):
    r = client.get("/api/life-events")
    assert r.status_code == 200
    data = r.json()
    assert [d["id"] for d in data] == [e.id for e in life_events.LIFE_EVENTS]
    for d in data:
        LifeEventOut.model_validate(d)


def test_unknown_event_is_404(client):
    assert client.post("/api/life-events/winning_lottery/apply", json={"profile": {}}).status_code == 404


# ------------------------------------------------------------------------------- apply
def test_apply_never_evaluates(client, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("a life event must not evaluate")
    monkeypatch.setattr(EligibilityEngine, "evaluate_all", boom)
    monkeypatch.setattr(EligibilityEngine, "evaluate", boom)
    for e in life_events.LIFE_EVENTS:
        data = _apply(client, e.id, Profile(state="Kerala"))
        assert not {"likely_eligible", "possibly_eligible", "results"} & set(data)


def test_prefill_is_visible_as_changed_fields(client):
    for e in life_events.LIFE_EVENTS:
        data = _apply(client, e.id, Profile(state="Kerala"))
        changed = {c["attribute"] for c in data["changed_fields"]}
        assert changed == set(e.prefill) | set(e.add_to_lists), e.id
        for c in data["changed_fields"]:
            assert data["proposed_profile"][c["attribute"]] == c["to"]
        assert data["filters"] == {"categories": list(e.categories), "level": e.level}


def test_apply_keeps_existing_values_and_reports_only_real_changes(client):
    data = _apply(client, "farming", Profile(state="Bihar", occupation=["teacher"], owns_agricultural_land=True))
    assert data["proposed_profile"]["occupation"] == ["teacher", "farmer"]
    assert data["changed_fields"] == [{"attribute": "occupation", "from": ["teacher"], "to": ["teacher", "farmer"]}]
    assert "owns_agricultural_land" not in [p["attribute"] for p in data["prompts"]]   # already answered
    again = _apply(client, "farming", Profile.model_validate(data["proposed_profile"]))
    assert again["changed_fields"] == []


def test_apply_shows_the_previous_value_it_replaces(client):
    data = _apply(client, "got_married", Profile(state="Goa", marital_status="unmarried"))
    assert data["changed_fields"] == [{"attribute": "marital_status", "from": "unmarried", "to": "married"}]


# ------------------------------------------------------------------------------- scenario 14
@pytest.mark.parametrize("event_id,start,manual", SCENARIO_14, ids=[s[0] for s in SCENARIO_14])
def test_scenario_14_prefill_equals_manual_profile(client, event_id, start, manual):
    data = _apply(client, event_id, start)
    assert Profile.model_validate(data["proposed_profile"]) == manual
    assert _evaluate(client, data["proposed_profile"]) == _evaluate(client, _dump(manual))
    filters = {"categories": data["filters"]["categories"]}
    assert _evaluate(client, data["proposed_profile"], filters) == _evaluate(client, _dump(manual), filters)


def test_scenario_14_prefill_is_editable(client):
    data = _apply(client, "starting_college", Profile(state="Kerala"))
    edited = {**data["proposed_profile"], "current_course_level": "postgraduate"}   # the user edits a pre-fill
    manual = sp.STARTING_COLLEGE.model_copy(update={"current_course_level": "postgraduate"})
    assert _evaluate(client, edited) == _evaluate(client, _dump(manual))
