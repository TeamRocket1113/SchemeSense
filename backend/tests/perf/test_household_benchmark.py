"""Household latency (CLAUDE.md section 5): POST /api/household/evaluate for 4 members, p95 < 1 s
server-side, measured in-process with TestClient (validation, 4 engine runs, formatting, JSON).
Run explicitly:  pytest -m perf -s tests/perf
"""

import statistics
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.perf

RUNS = 30
TARGET_P95_MS = 1000.0

HOUSEHOLD_4 = {
    "shared": {"state": "Uttar Pradesh", "domicile": "Uttar Pradesh", "annual_family_income": 96000,
               "bpl_status": True, "rural_or_urban": "rural", "social_category": "SC"},
    "members": [
        {"member_id": "student", "label": "Student", "relation": "child", "age": 19, "gender": "male",
         "student_status": True, "education_level": "class_12", "current_course_level": "undergraduate",
         "occupation": [], "existing_benefits": []},
        {"member_id": "farmer", "label": "Farmer", "relation": "self", "age": 46, "gender": "female",
         "occupation": ["farmer"], "owns_agricultural_land": True, "land_holding_area": 0.8,
         "farmer_category": "marginal", "marital_status": "married"},
        {"member_id": "spouse", "label": "Spouse", "relation": "spouse", "age": 49, "gender": "male",
         "occupation": ["agricultural_labourer"], "marital_status": "married"},
        {"member_id": "grandparent", "label": "Grandparent", "relation": "parent", "age": 65, "gender": "male",
         "senior_citizen": True, "marital_status": "widowed", "occupation": [], "receives_pension": False},
    ],
}


def test_household_4_members_p95(db_engine):
    body = {"household": HOUSEHOLD_4}
    with TestClient(app) as client:
        client.post("/api/household/evaluate", json=body)  # warm-up
        times, size = [], 0
        for _ in range(RUNS):
            t = time.perf_counter()
            r = client.post("/api/household/evaluate", json=body)
            times.append((time.perf_counter() - t) * 1000)
            assert r.status_code == 200
            size = len(r.content)
    p95 = statistics.quantiles(times, n=20)[-1]
    print(f"\nhousehold x4: p50 {statistics.median(times):.0f} ms, p95 {p95:.0f} ms, body {size / 1e6:.1f} MB")
    assert p95 < TARGET_P95_MS
