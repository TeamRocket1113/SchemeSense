"""Seeded data: exact row counts, CSV ⇄ DB agreement, and seed idempotency."""

import csv
import sys

import pytest
from sqlalchemy import text

from app.models import DATA_TABLES
from app.seed import seed
from app.sqlfiles import import_copy_specs
from tests.conftest import EXPECTED_ROW_COUNTS

csv.field_size_limit(sys.maxsize)


def _db_counts(engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            t: conn.execute(text(f"SELECT count(*) FROM schemesense.{t}")).scalar_one()
            for t in DATA_TABLES
        }


def test_row_counts_match_acceptance(db_engine):
    assert _db_counts(db_engine) == EXPECTED_ROW_COUNTS


def test_row_counts_match_csv_records(db_engine, csv_dir):
    db = _db_counts(db_engine)
    for spec in import_copy_specs():
        path = csv_dir.parent / spec.csv_path
        with path.open(newline="", encoding="utf-8") as fh:
            records = sum(1 for _ in csv.reader(fh)) - 1  # minus header
        assert db[spec.table] == records, f"{spec.table}: db={db[spec.table]} csv={records}"


def test_seed_refuses_non_empty_tables(db_engine):
    before = _db_counts(db_engine)
    with pytest.raises(SystemExit, match="Refusing to seed"):
        seed(reset=False)
    assert _db_counts(db_engine) == before


def test_spot_values_survive_copy(db_engine):
    """NULL '' handling, jsonb and booleans load as written in the CSV."""
    with db_engine.connect() as conn:
        assert conn.execute(text(
            "SELECT count(*) FROM schemesense.schemes WHERE application_deadline IS NOT NULL"
        )).scalar_one() == 0
        assert conn.execute(text(
            "SELECT count(*) FROM schemesense.schemes WHERE apply_url IS NOT NULL"
        )).scalar_one() == 1265
        assert conn.execute(text(
            "SELECT count(*) FROM schemesense.schemes WHERE NOT evaluate_for_individual_profile"
        )).scalar_one() == 462
        assert conn.execute(text(
            "SELECT count(*) FROM schemesense.schemes WHERE level = 'Central'"
        )).scalar_one() == 488
        assert conn.execute(text(
            "SELECT count(*) FROM schemesense.scheme_conditions WHERE evaluation_mode = 'profile_attribute'"
        )).scalar_one() == 12658
        cv = conn.execute(text(
            "SELECT comparison_value FROM schemesense.scheme_conditions "
            "WHERE condition_id = '66f2d1ea6d8f86fca119a681-c001'"
        )).scalar_one()
        assert cv == ["construction_worker"]
        assert conn.execute(text(
            "SELECT count(DISTINCT verification_status) FROM schemesense.schemes"
        )).scalar_one() == 1
