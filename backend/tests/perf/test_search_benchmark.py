"""Search latency (CLAUDE.md section 5): GET /api/search p95 < 500 ms after warm-up.

Each sample clears the query-embedding cache, so it includes embedding the query on CPU.
Run explicitly:  pytest -m perf -s tests/perf/test_search_benchmark.py
"""

import statistics
import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.search import embedder as emb_mod
from eval.search_cases import CASES, LANGS, SCENARIO_10

pytestmark = pytest.mark.perf

TARGET_P95_MS = 500.0


def test_search_p95(db_engine):
    queries = [getattr(c, lang) for c in CASES for lang in LANGS] + list(SCENARIO_10.values())
    filters = [{}, {"state": "Tamil Nadu"}, {"level": "Central"}]
    with TestClient(app) as client:
        assert emb_mod.wait_until_loaded(600) and emb_mod.status().state == "ready", emb_mod.status()
        for q in queries[:5]:  # warm-up
            client.get("/api/search", params={"q": q})
        times = []
        for f in filters:
            for q in queries:
                emb_mod.embed_query_cached.cache_clear()
                t = time.perf_counter()
                r = client.get("/api/search", params={"q": q, "k": 10, **f})
                times.append((time.perf_counter() - t) * 1000)
                assert r.status_code == 200 and r.json()["mode"] == "hybrid"
    p95 = statistics.quantiles(times, n=20)[-1]
    print(f"\nsearch: n={len(times)} p50 {statistics.median(times):.0f} ms, p95 {p95:.0f} ms, max {max(times):.0f} ms")
    assert p95 < TARGET_P95_MS
