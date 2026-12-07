from app.models import DATA_TABLES
from app.sqlfiles import import_copy_specs, pgvector_ddl, read_sql


def test_import_sql_parsed_in_order():
    specs = import_copy_specs()
    assert tuple(s.table for s in specs) == DATA_TABLES
    for s in specs:
        assert s.csv_path == f"data/{s.table}.csv"
        assert s.options == "FORMAT csv, HEADER true, NULL ''"
        assert len(s.columns) == len(set(s.columns))
    assert len(specs[0].columns) == 50  # schemes


def test_pgvector_dimension_replaced_without_touching_file():
    original = read_sql("schema_pgvector.sql")
    ddl = pgvector_ddl(768)
    assert "vector(768)" in ddl and "vector(1024)" not in ddl
    assert "vector(1024)" in original  # shipped file unchanged
    assert ddl.replace("vector(768)", "vector(1024)") == original
