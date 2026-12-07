# Database

PostgreSQL 16 with pgvector (`pgvector/pgvector:pg16`). Everything lives in schema `schemesense`.

| Step | What runs | Source |
|---|---|---|
| First container start | `db/init/00_extensions.sql` | `CREATE EXTENSION vector` |
| `alembic upgrade head` (backend start) | revision `0001_schema` | executes `SchemeSense_app_data/schema.sql` read from disk, unchanged |
| | revision `0002_pgvector` | executes `SchemeSense_app_data/schema_pgvector.sql` with `vector(1024)` replaced by `vector(EMBEDDING_DIM)` (768 for multilingual-e5-base); the file itself is not edited |
| `python -m app.seed` | COPY of the 11 CSVs | table order and column lists are parsed from `SchemeSense_app_data/import.sql`; one transaction |

The seed refuses to load into non-empty tables. `--reset` truncates the 11 data tables (and anything referencing them, e.g. embeddings) first.

```powershell
docker compose up -d --build
docker compose --profile seed run --rm seed
docker compose --profile seed run --rm seed --reset
```

The SQLAlchemy models in `backend/app/models/` mirror `schema.sql`; `backend/tests/db/test_model_parity.py` compares them with the live database and fails on any difference.
