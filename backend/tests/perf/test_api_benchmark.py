"""Endpoint latency (CLAUDE.md section 5): POST /api/eligibility/evaluate p95 < 300 ms server-side,
measured in-process with TestClient (includes validation, formatting and JSON serialisation).
Run explicitly:  pytest -m perf -s tests/perf
"""

import statistics
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.scenario_profiles import SCENARIO_PROFILES

pytestmark = pytest.mark.perf

RUNS = 40
TARGET_P95_MS = 300.0


def _p95(xs):
    return statistics.quantiles(xs, n=20)[-1]


@pytest.mark.parametrize("name", ["tn_student", "tn_student_high_income", "tn_student_no_income", "widow",
                                  "household_farmer"])
def test_evaluate_endpoint_p95(db_engine, name):
    body = {"profile": SCENARIO_PROFILES[name].model_dump(exclude_none=True, mode="json")}
    with TestClient(app) as client:
        client.post("/api/eligibility/evaluate", json=body)  # warm-up
        times, size = [], 0
        for _ in range(RUNS):
            t = time.perf_counter()
            r = client.post("/api/eligibility/evaluate", json=body)
            times.append((time.perf_counter() - t) * 1000)
            size = len(r.content)
    p95 = _p95(times)
    print(f"\n{name}: p50 {statistics.median(times):.0f} ms, p95 {p95:.0f} ms, body {size / 1e6:.1f} MB")
    assert p95 < TARGET_P95_MS
