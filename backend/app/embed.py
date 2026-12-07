"""Embed every citable section for vector search.

    python -m app.embed [--limit N] [--chunk 256] [--batch-size 32] [--check]

Reads SchemeSense_app_data/data/embedding_input.jsonl (one record per scheme section), embeds
the "text" field with the configured model (intfloat/multilingual-e5-base, prefix "passage: ")
on CPU and upserts into schemesense.scheme_embeddings with model_name, model_version (the
Hugging Face snapshot) and the sha256 of the embedded text.

Resumable: rows whose (section_id, model_name) already store the same text hash are skipped;
work is committed chunk by chunk, so an interrupted run continues where it stopped. For a bulk
load the HNSW index from schema_pgvector.sql is dropped first and rebuilt after loading.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.db import SCHEMA, get_engine
from app.sqlfiles import data_file, pgvector_index_ddl

log = logging.getLogger("app.embed")

JSONL_NAME = "data/embedding_input.jsonl"
# Below this many rows to embed, keep the index and let it update incrementally.
BULK_THRESHOLD = 2000


@dataclass(frozen=True, slots=True)
class Passage:
    section_id: str
    text: str
    text_hash: str


def text_hash(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def read_passages(path=None) -> Iterator[Passage]:
    path = path or data_file(JSONL_NAME)
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            t = rec["text"]
            if not isinstance(t, str) or not t.strip():
                raise ValueError(f"{path}:{n}: empty 'text' for id {rec.get('id')!r}")
            yield Passage(rec["id"], t, text_hash(t))


def plan(passages: Iterable[Passage], existing: dict[str, str]) -> list[Passage]:
    """Passages that need (re-)embedding: no row yet, or the stored hash differs from the text's."""
    return [p for p in passages if existing.get(p.section_id) != p.text_hash]


def existing_hashes(conn: Connection, model_name: str) -> dict[str, str]:
    return {r.section_id: r.embedded_text_hash for r in conn.execute(text(
        f"SELECT section_id, embedded_text_hash FROM {SCHEMA}.scheme_embeddings WHERE model_name = :m"
    ), {"m": model_name})}


def index_exists(conn: Connection, name: str) -> bool:
    return conn.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": f"{SCHEMA}.{name}"}).scalar_one()


def build_index(conn: Connection) -> float:
    name, ddl = pgvector_index_ddl()
    if index_exists(conn, name):
        return 0.0
    t0 = time.perf_counter()
    conn.execute(text("SET maintenance_work_mem = '1GB'"))
    # Serial build: a parallel HNSW build keeps its graph in dynamic shared memory sized to
    # maintenance_work_mem, which exceeds Docker's default 64 MB /dev/shm and fails with DiskFull.
    conn.execute(text("SET max_parallel_maintenance_workers = 0"))
    conn.execute(text(f"SET search_path = {SCHEMA}, public"))
    conn.exec_driver_sql(ddl)
    conn.execute(text(f"ANALYZE {SCHEMA}.scheme_embeddings"))
    return time.perf_counter() - t0


def _vec_literal(v) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in v) + "]"


_UPSERT = text(
    f"INSERT INTO {SCHEMA}.scheme_embeddings "
    f"(section_id, model_name, model_version, embedded_text_hash, embedding) "
    f"VALUES (:section_id, :model_name, :model_version, :h, CAST(:emb AS vector)) "
    f"ON CONFLICT (section_id, model_name) DO UPDATE SET model_version = EXCLUDED.model_version, "
    f"embedded_text_hash = EXCLUDED.embedded_text_hash, embedding = EXCLUDED.embedding, created_at = now()"
)


def run(*, limit: int | None, chunk: int, batch_size: int, check_only: bool) -> int:
    settings = get_settings()
    model_name = settings.embedding_model
    engine = get_engine()
    passages = list(read_passages())
    with engine.connect() as conn:
        todo = plan(passages, existing_hashes(conn, model_name))
    log.info("%d passages in %s; %d already embedded with %s; %d to embed",
             len(passages), JSONL_NAME, len(passages) - len(todo), model_name, len(todo))
    if check_only:
        return 0 if not todo else 1
    if limit is not None:
        todo = todo[:limit]

    idx_name, _ = pgvector_index_ddl()
    if todo:
        from app.search.embedder import load_embedder  # heavy import only when there is work

        try:
            import torch
            torch.set_num_threads(os.cpu_count() or 1)
        except ImportError:
            pass
        embedder = load_embedder(model_name)
        log.info("model %s loaded (snapshot %s, dim %d)", model_name, embedder.model_version, embedder.dim)

        if len(todo) >= BULK_THRESHOLD:
            with engine.begin() as conn:
                if index_exists(conn, idx_name):
                    conn.execute(text(f"DROP INDEX {SCHEMA}.{idx_name}"))
                    log.info("dropped %s for the bulk load; it is rebuilt at the end", idx_name)

        # Similar lengths in a batch keep padding (and CPU time) low.
        todo.sort(key=lambda p: len(p.text))
        t0, done = time.perf_counter(), 0
        for start in range(0, len(todo), chunk):
            part = todo[start:start + chunk]
            vecs = embedder.encode_passages([p.text for p in part], batch_size=batch_size)
            rows = [{"section_id": p.section_id, "model_name": model_name, "model_version": embedder.model_version,
                     "h": p.text_hash, "emb": _vec_literal(v)} for p, v in zip(part, vecs, strict=True)]
            with engine.begin() as conn:
                conn.execute(_UPSERT, rows)
            done += len(part)
            rate = done / (time.perf_counter() - t0)
            log.info("embedded %d/%d (%.1f passages/s, ~%.0f min left)", done, len(todo), rate,
                     (len(todo) - done) / rate / 60)

    with engine.begin() as conn:
        secs = build_index(conn)
        if secs:
            log.info("built %s in %.0f s", idx_name, secs)
        n = conn.execute(text(f"SELECT count(*) FROM {SCHEMA}.scheme_embeddings WHERE model_name = :m"),
                         {"m": model_name}).scalar_one()
    log.info("scheme_embeddings now holds %d rows for %s (of %d passages)", n, model_name, len(passages))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.embed", description=__doc__.split("\n\n")[0])
    ap.add_argument("--limit", type=int, default=None, help="embed at most N pending passages (smoke runs)")
    ap.add_argument("--chunk", type=int, default=256, help="passages per commit")
    ap.add_argument("--batch-size", type=int, default=32, help="model batch size")
    ap.add_argument("--check", action="store_true", help="only report how many passages still need embedding")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    return run(limit=args.limit, chunk=args.chunk, batch_size=args.batch_size, check_only=args.check)


if __name__ == "__main__":
    sys.exit(main())
