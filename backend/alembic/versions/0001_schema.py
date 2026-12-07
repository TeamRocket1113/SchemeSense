"""Create schema `schemesense` by executing SchemeSense_app_data/schema.sql unchanged.

Revision ID: 0001_schema
Revises:
Create Date: 2026-11-18
"""

from alembic import op

from app.sqlfiles import read_sql, run_raw_sql

revision = "0001_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    sql = read_sql("schema.sql")
    # schema.sql carries its own BEGIN/COMMIT, so run it outside Alembic's transaction.
    with op.get_context().autocommit_block():
        run_raw_sql(op.get_bind(), sql)


def downgrade() -> None:
    op.execute("DROP SCHEMA IF EXISTS schemesense CASCADE")
