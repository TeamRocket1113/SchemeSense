"""Read the SQL files shipped in SchemeSense_app_data (never edited, never retyped)."""

import re
from dataclasses import dataclass
from pathlib import Path

from app.config import get_settings


def data_file(name: str) -> Path:
    path = get_settings().data_dir / name
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} not found. Set DATA_DIR to the SchemeSense_app_data folder "
            "(it is mounted at /data inside the containers)."
        )
    return path


def read_sql(name: str) -> str:
    return data_file(name).read_text(encoding="utf-8")


def run_raw_sql(sqlalchemy_connection, sql: str) -> None:
    """Execute a multi-statement script on the raw psycopg connection.

    psycopg 3 accepts several statements in one execute() only when no parameters are passed,
    so the DBAPI cursor is used directly (no SQLAlchemy parameter parsing).
    """
    dbapi_conn = sqlalchemy_connection.connection.dbapi_connection
    with dbapi_conn.cursor() as cur:
        cur.execute(sql)


_PGVECTOR_DIM = re.compile(r"vector\((\d+)\)")


def pgvector_ddl(dim: int) -> str:
    """schema_pgvector.sql with its single vector(N) dimension replaced by `dim`."""
    sql = read_sql("schema_pgvector.sql")
    matches = _PGVECTOR_DIM.findall(sql)
    if len(matches) != 1:
        raise ValueError(f"expected exactly one vector(N) in schema_pgvector.sql, found {matches}")
    return _PGVECTOR_DIM.sub(f"vector({dim})", sql)


_CREATE_INDEX = re.compile(r"CREATE INDEX\s+(?P<name>\w+)\s+ON\s+scheme_embeddings\b[^;]*;", re.IGNORECASE)


def pgvector_index_ddl() -> tuple[str, str]:
    """(index name, CREATE INDEX statement) for the vector index declared in schema_pgvector.sql.

    The embed job drops this index before a bulk load and recreates it afterwards from the same
    statement, so the index definition has a single source. Run it with search_path=schemesense.
    """
    found = list(_CREATE_INDEX.finditer(read_sql("schema_pgvector.sql")))
    if len(found) != 1:
        raise ValueError(f"expected exactly one CREATE INDEX on scheme_embeddings, found {len(found)}")
    return found[0]["name"], found[0].group(0)


@dataclass(frozen=True)
class CopySpec:
    table: str
    columns: tuple[str, ...]
    csv_path: str  # as written in import.sql, relative to DATA_DIR
    options: str  # the WITH (...) clause contents


_COPY_LINE = re.compile(
    r"^\\copy\s+(?P<table>\w+)\s*\((?P<cols>[^)]*)\)\s+FROM\s+'(?P<path>[^']+)'\s+WITH\s*\((?P<opts>.*)\)\s*$",
    re.IGNORECASE,
)


def import_copy_specs() -> list[CopySpec]:
    """Parse the \\copy lines of import.sql, preserving order, column lists and options."""
    specs: list[CopySpec] = []
    for line in read_sql("import.sql").splitlines():
        line = line.strip()
        if not line.lower().startswith("\\copy"):
            continue
        m = _COPY_LINE.match(line)
        if not m:
            raise ValueError(f"unrecognised \\copy line in import.sql: {line[:120]}")
        cols = tuple(c.strip() for c in m["cols"].split(","))
        specs.append(CopySpec(m["table"], cols, m["path"], m["opts"].strip()))
    if not specs:
        raise ValueError("no \\copy lines found in import.sql")
    return specs
