"""pgvector extension and scheme_embeddings, from SchemeSense_app_data/schema_pgvector.sql.

The file ships with vector(1024); the dimension is replaced in memory with EMBEDDING_DIM
(768 for intfloat/multilingual-e5-base). The file itself is not edited.

Revision ID: 0002_pgvector
Revises: 0001_schema
Create Date: 2026-11-18
"""

from alembic import op

from app.config import get_settings
from app.sqlfiles import pgvector_ddl, run_raw_sql

revision = "0002_pgvector"
down_revision = "0001_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    run_raw_sql(op.get_bind(), pgvector_ddl(get_settings().embedding_dim))


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS schemesense.scheme_embeddings")
