"""The embedding job's output in the database: complete, hash-consistent, indexed.

Fails (never skips) when the embeddings have not been built: run `python -m app.embed`.
"""

from __future__ import annotations

from sqlalchemy import text

from app.config import get_settings
from app.embed import existing_hashes, plan, read_passages
from app.sqlfiles import pgvector_index_ddl

S = "schemesense"


def test_every_passage_is_embedded_with_the_current_text_hash(db_engine, csv_dir):
    model = get_settings().embedding_model
    passages = list(read_passages())
    assert len(passages) == 62785
    with db_engine.connect() as conn:
        pending = plan(passages, existing_hashes(conn, model))
    assert not pending, (f"{len(pending)} passages are not embedded (or changed) for {model}; "
                         "run `python -m app.embed`")


def test_embedding_rows_are_well_formed(db_engine):
    model = get_settings().embedding_model
    with db_engine.connect() as conn:
        r = conn.execute(text(
            f"SELECT count(*) AS n, count(DISTINCT model_version) AS versions, "
            f"min(vector_dims(embedding)) AS dmin, max(vector_dims(embedding)) AS dmax, "
            f"bool_and(embedded_text_hash ~ '^[0-9a-f]{{64}}$') AS hashes_ok, "
            f"min(vector_norm(embedding)) AS nmin, max(vector_norm(embedding)) AS nmax "
            f"FROM {S}.scheme_embeddings WHERE model_name = :m"), {"m": model}).one()
        other = conn.execute(text(f"SELECT count(*) FROM {S}.scheme_embeddings WHERE model_name <> :m"),
                             {"m": model}).scalar_one()
    assert r.n == 62785 and other == 0
    assert r.versions == 1                       # one snapshot of the model for the whole table
    assert r.dmin == r.dmax == get_settings().embedding_dim
    assert r.hashes_ok
    assert 0.999 < r.nmin <= r.nmax < 1.001      # normalised, so cosine distance is meaningful


def test_hnsw_index_exists_after_loading(db_engine):
    name, _ = pgvector_index_ddl()
    with db_engine.connect() as conn:
        d = conn.execute(text("SELECT indexdef FROM pg_indexes WHERE schemaname = :s AND indexname = :n"),
                         {"s": S, "n": name}).scalar_one_or_none()
    assert d is not None and "hnsw" in d and "vector_cosine_ops" in d
