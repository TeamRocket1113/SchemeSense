-- Runs once, when the Postgres volume is first created.
-- Alembic revision 0002 also issues CREATE EXTENSION IF NOT EXISTS, so this is only a convenience.
CREATE EXTENSION IF NOT EXISTS vector;
