"""Load the 11 SchemeSense CSVs into Postgres.

    python -m app.seed            # refuses if any data table already has rows
    python -m app.seed --reset    # truncates the data tables first

Table order, column lists and COPY options are parsed from SchemeSense_app_data/import.sql.
All tables load inside one transaction: either everything is loaded or nothing is.
"""

import argparse
import sys
import time

import psycopg
from psycopg import sql

from app.config import get_settings
from app.db import SCHEMA
from app.sqlfiles import CopySpec, import_copy_specs

_CHUNK = 1 << 20  # 1 MiB


def _libpq_url(sqlalchemy_url: str) -> str:
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://", 1)


def _count(cur: psycopg.Cursor, table: str) -> int:
    cur.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(SCHEMA, table)))
    row = cur.fetchone()
    assert row is not None
    return int(row[0])


def _copy_one(cur: psycopg.Cursor, spec: CopySpec) -> int:
    path = get_settings().data_dir / spec.csv_path
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} not found. The CSVs are gitignored: copy SchemeSense_app_data/data/ into place."
        )
    stmt = sql.SQL("COPY {} ({}) FROM STDIN WITH ({})").format(
        sql.Identifier(SCHEMA, spec.table),
        sql.SQL(", ").join(sql.Identifier(c) for c in spec.columns),
        sql.SQL(spec.options),  # verbatim from import.sql, e.g. FORMAT csv, HEADER true, NULL ''
    )
    with path.open("rb") as fh, cur.copy(stmt) as copy:
        while chunk := fh.read(_CHUNK):
            copy.write(chunk)
    return _count(cur, spec.table)


def seed(reset: bool = False) -> dict[str, int]:
    specs = import_copy_specs()
    tables = [s.table for s in specs]
    counts: dict[str, int] = {}

    with psycopg.connect(_libpq_url(get_settings().database_url)) as conn:
        with conn.cursor() as cur:
            existing = {t: _count(cur, t) for t in tables}
            non_empty = {t: n for t, n in existing.items() if n}
            if non_empty and not reset:
                raise SystemExit(
                    "Refusing to seed: tables already contain rows "
                    f"({', '.join(f'{t}={n}' for t, n in non_empty.items())}). "
                    "Run with --reset to truncate and reload."
                )
            if reset:
                print("Truncating data tables (CASCADE also clears rows that reference them).")
                cur.execute(
                    sql.SQL("TRUNCATE {} CASCADE").format(
                        sql.SQL(", ").join(sql.Identifier(SCHEMA, t) for t in tables)
                    )
                )
            for spec in specs:
                t0 = time.perf_counter()
                counts[spec.table] = _copy_one(cur, spec)
                print(f"  {spec.table:<28} {counts[spec.table]:>8} rows  {time.perf_counter() - t0:6.1f}s")
        conn.commit()  # single transaction for truncate + all COPYs

    # ANALYZE cannot run inside a transaction block with other work in some setups; run it separately.
    with psycopg.connect(_libpq_url(get_settings().database_url), autocommit=True) as conn:
        for t in tables:
            conn.execute(sql.SQL("ANALYZE {}").format(sql.Identifier(SCHEMA, t)))
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.seed", description=__doc__.splitlines()[1])
    parser.add_argument("--reset", action="store_true", help="truncate the data tables before loading")
    args = parser.parse_args(argv)
    t0 = time.perf_counter()
    print(f"Seeding from {get_settings().data_dir}")
    counts = seed(reset=args.reset)
    print(f"Loaded {sum(counts.values())} rows into {len(counts)} tables in {time.perf_counter() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
