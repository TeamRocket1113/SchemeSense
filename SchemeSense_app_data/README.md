# SchemeSense: app development files

Only what the running app needs. The full package (reports, review sheets, pipeline) is in SchemeSense_dataset_v1.zip.

| File | Use |
|---|---|
| `schema.sql` | Creates all tables in schema `schemesense` (use it as your first Alembic migration) |
| `import.sql` | Loads the 11 CSVs in `data/` |
| `data/*.csv` | The 11 tables the app reads |
| `schema_pgvector.sql` + `data/embedding_input.jsonl` | Semantic search (embed the jsonl with your multilingual model, then insert) |
| `backend/engine.py` | Reference eligibility engine: pass/fail/unknown, what-if, follow-up, checklist. Port it into a FastAPI service |
| `DATA_DICTIONARY.md` | Column meanings + the profile format the engine expects |

## Load

```bash
cd SchemeSense_app_data
createdb schemesense
psql -d schemesense -v ON_ERROR_STOP=1 -f schema.sql -f import.sql
```

`schema.sql` also creates empty tables for `data_quality_issues`, `transformation_log`, `verification_events` and `translations`; the app fills or uses them later.
`engine.py` reads CSVs: `Engine("data")` works as-is for quick testing.
