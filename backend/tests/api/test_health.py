from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import EXPECTED_ROW_COUNTS


def test_health_reports_db_and_counts(db_engine):
    with TestClient(app) as client:
        r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["db"] == "ok"
    assert body["counts"] == EXPECTED_ROW_COUNTS
    assert body["embeddings"]["model"] == "intfloat/multilingual-e5-base"
    assert body["engine_loaded"] is True  # loaded once in the app lifespan (Phase 2)


def test_json_is_gzipped_but_chat_stream_is_not():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        res = client.post("/api/eligibility/evaluate", json={"profile": {"state": "Tamil Nadu"}},
                          headers={"Accept-Encoding": "gzip"})
        assert res.status_code == 200 and res.headers.get("content-encoding") == "gzip"
        with client.stream("POST", "/api/chat", json={"messages": [{"role": "user", "content": "hello"}]},
                           headers={"Accept-Encoding": "gzip"}) as chat:
            assert chat.status_code == 200
            assert "content-encoding" not in chat.headers
            assert chat.headers["content-type"].startswith("text/event-stream")
