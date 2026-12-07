"""GET /api/meta/profile-schema: one entry per structured attribute, values the API accepts."""

from fastapi.testclient import TestClient

from app.household.models import SHARED_ATTRIBUTES
from app.main import app
from app.vocab import FIXED_ATTRIBUTES, PROFILE_FIELDS


def test_profile_schema_covers_every_structured_attribute():
    with TestClient(app) as client:
        res = client.get("/api/meta/profile-schema")
    assert res.status_code == 200
    fields = res.json()
    assert [f["attribute"] for f in fields] == list(PROFILE_FIELDS)
    for f in fields:
        assert f["input_type"] == PROFILE_FIELDS[f["attribute"]][0]
        assert f["is_fixed"] == (f["attribute"] in FIXED_ATTRIBUTES)
        assert f["is_shared_household"] == (f["attribute"] in SHARED_ATTRIBUTES)
        assert f["group"] in {"location", "personal", "income", "education", "work", "family", "other"}
        if f["input_type"] in ("enum", "enum_list"):
            assert f["allowed_values"], f["attribute"]
        else:
            assert f["allowed_values"] == []


def test_profile_schema_values_are_accepted_by_evaluate():
    with TestClient(app) as client:
        fields = client.get("/api/meta/profile-schema").json()
        profile = {}
        for f in fields:
            if f["input_type"] == "enum":
                profile[f["attribute"]] = f["allowed_values"][0]["value"]
            elif f["input_type"] == "enum_list":
                profile[f["attribute"]] = [f["allowed_values"][0]["value"]]
        res = client.post("/api/eligibility/evaluate", json={"profile": profile})
    assert res.status_code == 200, res.text
