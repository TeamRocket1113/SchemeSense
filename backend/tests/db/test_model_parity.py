"""Models must mirror the live database (built from schema.sql) exactly."""

from sqlalchemy import Column, MetaData, Text, text

from app.models import Base, VerificationLevel
from tests.db.schema_diff import diff_metadata


def test_models_match_live_database(db_engine):
    with db_engine.connect() as conn:
        problems = diff_metadata(conn, Base.metadata, enums=[VerificationLevel])
    assert problems == [], "Model/DB differences:\n" + "\n".join(problems)


def test_diff_detects_differences(db_engine):
    """Guard against a comparator that silently passes everything."""
    md = MetaData(schema="schemesense")
    for t in Base.metadata.sorted_tables:
        t.to_metadata(md)
    schemes = md.tables["schemesense.schemes"]
    schemes.append_column(Column("not_in_schema_sql", Text))
    schemes.c.slug.nullable = True
    md.remove(md.tables["schemesense.translations"])

    with db_engine.connect() as conn:
        problems = diff_metadata(conn, md)
    joined = "\n".join(problems)
    assert "schemes.not_in_schema_sql: column in model, missing from database" in joined
    assert "schemes.slug: nullable model=True db=False" in joined
    assert "table translations: in database, missing from models" in joined
    # the original metadata is untouched
    assert "not_in_schema_sql" not in Base.metadata.tables["schemesense.schemes"].c
    assert Base.metadata.tables["schemesense.schemes"].c.slug.nullable is False


def test_vector_dimension_is_768(db_engine):
    with db_engine.connect() as conn:
        t = conn.execute(
            text(
                "SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
                "WHERE a.attrelid = 'schemesense.scheme_embeddings'::regclass AND a.attname = 'embedding'"
            )
        ).scalar_one()
    assert t.endswith("vector(768)")
