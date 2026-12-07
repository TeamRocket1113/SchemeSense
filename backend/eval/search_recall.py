"""Retrieval evaluation for /api/search: recall@k per language, hybrid vs keyword-only.

    python -m eval.search_recall [--out eval/reports]

Each case has one gold scheme, so recall@k is the share of queries whose gold scheme appears in
the top k schemes. MRR@10 is also reported. Writes search_recall.md and search_recall.json.
Numbers come only from running the API; nothing is estimated.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.search import embedder as emb_mod
from eval.search_cases import CASES, LANGS

KS = (1, 5, 10)


def run_queries(client: TestClient, force_keyword: bool) -> dict:
    saved = (emb_mod.get_query_embedder(), emb_mod.status())
    if force_keyword:
        emb_mod.set_for_tests(None, emb_mod.EmbedderStatus("unavailable", saved[1].model_name,
                                                           reason="disabled for the keyword-only baseline"))
    try:
        out: dict = {}
        for lang in LANGS:
            rows = []
            for c in CASES:
                q = getattr(c, lang)
                r = client.get("/api/search", params={"q": q, "lang": lang, "k": 10})
                r.raise_for_status()
                body = r.json()
                ids = [it["scheme_id"] for it in body["items"]]
                rank = ids.index(c.gold_scheme_id) + 1 if c.gold_scheme_id in ids else None
                rows.append({"gold": c.gold_scheme_id, "note": c.note, "query": q, "rank": rank,
                             "mode": body["mode"], "top3": [it["scheme_name"] for it in body["items"][:3]],
                             "latency_ms": body["latency_ms"]})
            n = len(rows)
            out[lang] = {
                "rows": rows,
                "recall": {k: sum(1 for x in rows if x["rank"] and x["rank"] <= k) / n for k in KS},
                "mrr10": sum(1 / x["rank"] for x in rows if x["rank"]) / n,
                "modes": sorted({x["mode"] for x in rows}),
            }
        return out
    finally:
        emb_mod.set_for_tests(*saved)


def latency(client: TestClient, rounds: int = 3) -> dict:
    samples = []
    for _ in range(rounds):
        for c in CASES:
            for lang in LANGS:
                emb_mod.embed_query_cached.cache_clear()   # include query embedding in every sample
                t0 = time.perf_counter()
                client.get("/api/search", params={"q": getattr(c, lang), "k": 10}).raise_for_status()
                samples.append((time.perf_counter() - t0) * 1000)
    samples.sort()
    return {"n": len(samples), "p50_ms": round(statistics.median(samples), 1),
            "p95_ms": round(samples[int(0.95 * (len(samples) - 1))], 1), "max_ms": round(samples[-1], 1)}


def to_markdown(hyb: dict, kw: dict, lat: dict, model: str, version: str | None) -> str:
    lines = [
        "# Search retrieval evaluation (Phase 6)", "",
        f"Date: {date.today().isoformat()}. Model: `{model}` (snapshot `{version}`). "
        f"{len(CASES)} intents × {len(LANGS)} languages, one gold scheme each (see `eval/search_cases.py`).",
        "Hindi and Tamil queries are development translations, not yet checked by native speakers. "
        "A sample of 10 queries per language is small: one query moves recall by 10 points.", "",
        "| Language | Mode | recall@1 | recall@5 | recall@10 | MRR@10 |", "|---|---|---|---|---|---|",
    ]
    for lang in LANGS:
        for label, res in (("hybrid", hyb), ("keyword only", kw)):
            r = res[lang]
            lines.append(f"| {lang} | {label} | {r['recall'][1]:.0%} | {r['recall'][5]:.0%} | "
                         f"{r['recall'][10]:.0%} | {r['mrr10']:.2f} |")
    lines += ["", f"Latency over {lat['n']} warm requests through the app (in-process client): "
              f"p50 {lat['p50_ms']} ms, p95 {lat['p95_ms']} ms, max {lat['max_ms']} ms.", "",
              "## Per query (hybrid)", "", "| Lang | Gold scheme | Rank | Top result |", "|---|---|---|---|"]
    for lang in LANGS:
        for x in hyb[lang]["rows"]:
            lines.append(f"| {lang} | {x['note']} | {x['rank'] or '–'} | {x['top3'][0] if x['top3'] else '–'} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="eval/reports")
    args = ap.parse_args()
    with TestClient(app) as client:
        if not emb_mod.wait_until_loaded(600) or emb_mod.status().state != "ready":
            print(f"query model not ready: {emb_mod.status()}")
        st = emb_mod.status()
        hyb = run_queries(client, force_keyword=False)
        kw = run_queries(client, force_keyword=True)
        lat = latency(client)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "search_recall.json").write_text(json.dumps(
        {"model": st.model_name, "model_version": st.model_version, "hybrid": hyb, "keyword_only": kw,
         "latency": lat}, ensure_ascii=False, indent=2), encoding="utf-8")
    md = to_markdown(hyb, kw, lat, st.model_name, st.model_version)
    (out / "search_recall.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
