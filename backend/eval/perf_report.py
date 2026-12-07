"""Latency report (CLAUDE.md section 5): p50 / p95 per operation, measured through the app.

    python -m eval.perf_report [--runs 40] [--out eval/reports]

Every sample is a full in-process request (TestClient): validation, engine, formatting, JSON and
gzip, so it is server-side time without network. Chat is the exception: its first token is timed
over a real HTTP stream to the running server (--live-url), because TestClient buffers responses. Writes perf.md and perf.json. Numbers come only
from running the app; the report says which targets are met and which have no CLAUDE.md target.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.search import embedder as emb_mod
from eval.search_cases import CASES, LANGS
from tests.perf.test_household_benchmark import HOUSEHOLD_4
from tests.scenario_profiles import SCENARIO_PROFILES

PM_USP = "62f086cf0d19ad9bf55aaf8a"          # scenario-2 anchor scheme
PMAY_G = "62ac1088144a74bd6d761ad7"          # deepest tree with several applicant groups (scenario 9)

TARGETS_MS = {  # CLAUDE.md section 5 (p95). None: no target in CLAUDE.md.
    "evaluate": 300, "household_evaluate_4": 1000, "search": 500, "chat_first_token": 3000,
    "explain": None, "what_if": None, "what_if_suggestions": None, "follow_up": None, "graph_unlocks": None,
}
NOTES = {
    "chat_first_token": "CLAUDE.md target applies when an LLM is configured.",
    "what_if_suggestions": "docs/PLAN.md P11 aims for p95 < 1.5 s (re-runs the engine per candidate).",
}


def _p(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(q * (len(xs) - 1)))]


def _profile(name: str) -> dict:
    return SCENARIO_PROFILES[name].model_dump(exclude_none=True, mode="json")


def time_calls(fn: Callable[[], object], runs: int, warmup: int = 2) -> list[float]:
    for _ in range(warmup):
        fn()
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return out


def _ok(r):
    assert r.status_code == 200, r.text[:300]
    return r


def chat_first_token_ms(client, question: str, profile: dict | None) -> tuple[float, float]:
    """(ms to the first `token` event, ms to `final`). Falls back to `final` if no token is streamed.

    `client` must stream for real (httpx against the running server): Starlette's TestClient
    buffers the whole response, which would make "first token" equal "last byte".
    """
    body = {"messages": [{"role": "user", "content": question}], "language": "en"}
    if profile:
        body["profile"] = profile
    t0 = time.perf_counter()
    first = end = None
    with client.stream("POST", "/api/chat", json=body) as r:
        assert r.status_code == 200
        for line in r.iter_lines():
            if first is None and line.startswith("event: token"):
                first = (time.perf_counter() - t0) * 1000
            if end is None and (line.startswith("event: final") or line.startswith("event: error")):
                end = (time.perf_counter() - t0) * 1000
    assert end is not None, "stream ended without a final event"
    return (first if first is not None else end), end


CHAT_QUESTIONS = [
    ("How much money does PM-USP Central Sector Scholarship give?", None),
    ("What documents are needed for Pradhan Mantri Awaas Yojana - Gramin?", None),
    ("Am I eligible for PM-USP Central Sector Scholarship?", "tn_student"),
    ("Which scholarships can I get?", "tn_student"),
    ("What if my family income were 2 lakh?", "tn_student_high_income"),
]


def measure(runs: int, live_url: str) -> dict:
    res: dict[str, dict] = {}

    def record(name: str, xs: list[float], detail: str) -> None:
        r = res.setdefault(name, {"samples": [], "details": []})
        r["samples"] += xs
        r["details"].append({"case": detail, "n": len(xs), "p50_ms": round(statistics.median(xs), 1),
                             "p95_ms": round(_p(xs, 0.95), 1)})

    t0 = time.perf_counter()
    with TestClient(app) as client:
        startup_s = time.perf_counter() - t0
        emb_ready = emb_mod.wait_until_loaded(600) and emb_mod.status().state == "ready"

        for name in ("tn_student", "household_farmer", "widow", "tn_student_no_income", "starting_business"):
            body = {"profile": _profile(name)}
            record("evaluate", time_calls(lambda: _ok(client.post("/api/eligibility/evaluate", json=body)), runs),
                   name)

        hh = {"household": HOUSEHOLD_4}
        record("household_evaluate_4", time_calls(
            lambda: _ok(client.post("/api/household/evaluate", json=hh)), max(10, runs // 2)), "4 members, UP")

        for sid, name in ((PM_USP, "tn_student"), (PMAY_G, "household_farmer")):
            body = {"profile": _profile(name)}
            record("explain", time_calls(
                lambda: _ok(client.post(f"/api/eligibility/explain/{sid}", json=body)), runs), f"{sid} / {name}")

        for name, changes in (("tn_student_high_income", {"annual_family_income": 250000}),
                              ("tn_student", {"education_level": "undergraduate", "marks_percentage": 90}),
                              ("widow", {"age": 60})):
            body = {"profile": _profile(name), "changes": changes}
            record("what_if", time_calls(lambda: _ok(client.post("/api/eligibility/what-if", json=body)), runs),
                   f"{name} {sorted(changes)}")

        for name in ("tn_student_high_income", "household_farmer", "widow"):
            body = {"profile": _profile(name)}
            record("what_if_suggestions", time_calls(
                lambda: _ok(client.post("/api/eligibility/what-if/suggestions", json=body)), max(10, runs // 2)),
                name)

        for name in ("tn_student", "starting_college", "farming"):
            body = {"profile": _profile(name)}
            record("follow_up", time_calls(
                lambda: _ok(client.post("/api/eligibility/follow-up", json=body)), runs), name)

        queries = [(getattr(c, lang), lang) for c in CASES for lang in LANGS]
        xs = []
        for q, lang in queries * 2:
            emb_mod.embed_query_cached.cache_clear()          # include query embedding every time
            t = time.perf_counter()
            _ok(client.get("/api/search", params={"q": q, "lang": lang, "k": 10}))
            xs.append((time.perf_counter() - t) * 1000)
        record("search", xs, f"{len(queries)} queries x2, mode={'hybrid' if emb_ready else 'keyword_only'}")

        for name in ("tn_student", "household_farmer"):
            body = {"profile": _profile(name)}
            record("graph_unlocks", time_calls(
                lambda: _ok(client.post("/api/graph/unlocks", json=body)), runs), f"profile basis: {name}")
        ids_body = {"scheme_ids": [PM_USP, PMAY_G, "62a0702feaca073ef50831fe", "66bee52d5846adc195a197c6",
                                   "6797933ddf7f9829793f03be"]}
        record("graph_unlocks", time_calls(
            lambda: _ok(client.post("/api/graph/unlocks", json=ids_body)), runs), "5 scheme_ids")

        first, final = [], []
        try:
            live = httpx.Client(base_url=live_url, timeout=60)
            live.get("/api/health").raise_for_status()
        except httpx.HTTPError as exc:
            live = None
            res["chat_first_token"] = {"samples": [], "details": [],
                                       "skipped": f"no running server at {live_url} ({type(exc).__name__})"}
        if live is not None:
            try:
                for q, prof in CHAT_QUESTIONS:      # warm-up
                    chat_first_token_ms(live, q, _profile(prof) if prof else None)
                for _ in range(max(4, runs // 8)):
                    for q, prof in CHAT_QUESTIONS:
                        a, b = chat_first_token_ms(live, q, _profile(prof) if prof else None)
                        first.append(a)
                        final.append(b)
            finally:
                live.close()
            record("chat_first_token", first, f"{len(CHAT_QUESTIONS)} questions over HTTP to {live_url}, "
                   f"LLM_PROVIDER={get_settings().llm_provider}")
            res["chat_first_token"]["final_p95_ms"] = round(_p(final, 0.95), 1)

    out = {}
    for name, r in res.items():
        xs = r["samples"]
        target = TARGETS_MS.get(name)
        if not xs:   # never reported as met: the operation was not measured
            out[name] = {"n": 0, "p50_ms": None, "p95_ms": None, "max_ms": None, "target_p95_ms": target,
                         "meets_target": None, "note": f"NOT MEASURED: {r.get('skipped')}", "details": []}
            continue
        p95 = round(_p(xs, 0.95), 1)
        out[name] = {"n": len(xs), "p50_ms": round(statistics.median(xs), 1), "p95_ms": p95,
                     "max_ms": round(max(xs), 1), "target_p95_ms": target,
                     "meets_target": None if target is None else p95 < target,
                     "note": NOTES.get(name), "details": r["details"]}
        if "final_p95_ms" in r:
            out[name]["final_event_p95_ms"] = r["final_p95_ms"]
    return {"date": date.today().isoformat(), "startup_s": round(startup_s, 2),
            "embedding_model_ready": emb_ready, "llm_provider": get_settings().llm_provider,
            "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
            "results": out}


def to_markdown(rep: dict) -> str:
    lines = [
        "# Latency report", "",
        f"Date: {rep['date']}. {rep['machine']} (inside the backend container). "
        f"Startup (engine, catalog, graph): {rep['startup_s']} s. Query embedding model ready: "
        f"{rep['embedding_model_ready']}. LLM provider: `{rep['llm_provider']}`.",
        "Server-side, in-process requests (no network). p95 over all samples of an operation.", "",
        "| Operation | n | p50 ms | p95 ms | max ms | Target p95 | Met |", "|---|---|---|---|---|---|---|",
    ]
    for name, r in rep["results"].items():
        tgt = f"< {r['target_p95_ms']} ms" if r["target_p95_ms"] else "none"
        met = {True: "yes", False: "**no**", None: "–"}[r["meets_target"]]
        cell = lambda v: "not measured" if v is None else v  # noqa: E731
        lines.append(f"| {name} | {r['n']} | {cell(r['p50_ms'])} | {cell(r['p95_ms'])} | {cell(r['max_ms'])} | "
                     f"{tgt} | {met} |")
    lines += ["", "## Notes", ""]
    for name, r in rep["results"].items():
        if r.get("note"):
            lines.append(f"- **{name}**: {r['note']}")
    if "chat_first_token" in rep["results"]:
        c = rep["results"]["chat_first_token"]
        lines.append(f"- **chat_first_token**: time to the first `token` SSE event; p95 to the `final` event "
                     f"{c.get('final_event_p95_ms')} ms.")
    lines += ["", "## Per case", "", "| Operation | Case | n | p50 ms | p95 ms |", "|---|---|---|---|---|"]
    for name, r in rep["results"].items():
        for d in r["details"]:
            lines.append(f"| {name} | {d['case']} | {d['n']} | {d['p50_ms']} | {d['p95_ms']} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=40)
    ap.add_argument("--out", default="eval/reports")
    ap.add_argument("--live-url", default="http://localhost:8000",
                    help="running server used for chat streaming (first token needs a real stream)")
    args = ap.parse_args()
    rep = measure(args.runs, args.live_url)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "perf.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    md = to_markdown(rep)
    (out / "perf.md").write_text(md, encoding="utf-8")
    print(md)
    failed = [n for n, r in rep["results"].items() if r["meets_target"] is False]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
