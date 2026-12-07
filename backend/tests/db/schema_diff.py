"""Compare SQLAlchemy metadata with the live `schemesense` schema.

Checked per table: column names and order-independent set, exact Postgres type (format_type),
NOT NULL, server default, generated columns, primary key, foreign keys (target, ON DELETE,
DEFERRABLE / INITIALLY), unique constraints and the number of CHECK constraints.
Enum labels of verification_level are checked as well. Views are not modelled.
"""

import re
from collections.abc import Iterable

from sqlalchemy import BigInteger, Connection, MetaData, Table, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.schema import CheckConstraint, UniqueConstraint

SCHEMA = "schemesense"
_DIALECT = postgresql.dialect()

_TYPE_MAP = [
    (re.compile(r"^VARCHAR\((\d+)\)$"), r"character varying(\1)"),
    (re.compile(r"^NUMERIC\((\d+), (\d+)\)$"), r"numeric(\1,\2)"),
    (re.compile(r"^TIMESTAMP WITH TIME ZONE$"), "timestamp with time zone"),
    (re.compile(r"^VECTOR\((\d+)\)$"), r"vector(\1)"),
]


def model_type(col) -> str:
    if isinstance(col.type, ENUM):
        return col.type.name
    compiled = col.type.compile(dialect=_DIALECT)
    for pat, repl in _TYPE_MAP:
        if pat.match(compiled):
            return pat.sub(repl, compiled)
    return compiled.lower()


def _norm_default(expr: str | None) -> str | None:
    if expr is None:
        return None
    expr = re.sub(r"::[\w.]+(\s+varying)?", "", expr.strip())  # drop ::type casts
    return expr.lower()


def model_default(col) -> str | None:
    if col.computed is not None:
        return None
    if col.server_default is not None:
        return _norm_default(str(col.server_default.arg.text))
    if col.primary_key and isinstance(col.type, BigInteger) and col.autoincrement is True:
        return "nextval"
    return None


def _db_columns(conn: Connection, table: str) -> dict[str, dict]:
    rows = conn.execute(
        text(
            """
            SELECT a.attname, format_type(a.atttypid, a.atttypmod) AS type, a.attnotnull,
                   pg_get_expr(d.adbin, d.adrelid) AS default_expr, a.attgenerated
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE n.nspname = :s AND c.relname = :t AND a.attnum > 0 AND NOT a.attisdropped
            """
        ),
        {"s": SCHEMA, "t": table},
    ).mappings()
    out = {}
    for r in rows:
        generated = r["attgenerated"] == "s"
        default = None if generated else r["default_expr"]
        if default and default.startswith("nextval("):
            default = "nextval"
        out[r["attname"]] = {
            "type": re.sub(rf"^{SCHEMA}\.", "", r["type"]).replace("public.", ""),
            "nullable": not r["attnotnull"],
            "default": _norm_default(default) if default != "nextval" else "nextval",
            "generated": generated,
        }
    return out


def _fk_tuples_model(table: Table) -> set[tuple]:
    out = set()
    for fk in table.foreign_keys:
        out.add(
            (
                fk.parent.name,
                fk.column.table.name,
                fk.column.name,
                (fk.ondelete or "NO ACTION").upper(),
                bool(fk.deferrable),
                (fk.initially or "IMMEDIATE").upper() if fk.deferrable else None,
            )
        )
    return out


def _fk_tuples_db(insp, table: str) -> set[tuple]:
    out = set()
    for fk in insp.get_foreign_keys(table, schema=SCHEMA):
        opts = fk.get("options", {})
        deferrable = bool(opts.get("deferrable"))
        for c, rc in zip(fk["constrained_columns"], fk["referred_columns"], strict=True):
            out.add(
                (
                    c,
                    fk["referred_table"],
                    rc,
                    (opts.get("ondelete") or "NO ACTION").upper(),
                    deferrable,
                    (opts.get("initially") or "IMMEDIATE").upper() if deferrable else None,
                )
            )
    return out


def _unique_model(table: Table) -> set[tuple[str, ...]]:
    out = {tuple(c.name for c in uc.columns) for uc in table.constraints if isinstance(uc, UniqueConstraint)}
    out |= {(c.name,) for c in table.columns if c.unique}
    return out


def _db_tables(conn: Connection) -> set[str]:
    return set(
        conn.execute(
            text(
                "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = :s AND c.relkind IN ('r','p')"
            ),
            {"s": SCHEMA},
        ).scalars()
    )


def diff_metadata(conn: Connection, metadata: MetaData, enums: Iterable[ENUM] = ()) -> list[str]:
    problems: list[str] = []
    insp = inspect(conn)
    model_tables = {t.name: t for t in metadata.sorted_tables if t.schema == SCHEMA}
    db_tables = _db_tables(conn)

    for name in sorted(db_tables - model_tables.keys()):
        problems.append(f"table {name}: in database, missing from models")
    for name in sorted(model_tables.keys() - db_tables):
        problems.append(f"table {name}: in models, missing from database")

    for name in sorted(model_tables.keys() & db_tables):
        table = model_tables[name]
        db_cols = _db_columns(conn, name)
        m_cols = {c.name: c for c in table.columns}
        for c in sorted(db_cols.keys() - m_cols.keys()):
            problems.append(f"{name}.{c}: column in database, missing from model")
        for c in sorted(m_cols.keys() - db_cols.keys()):
            problems.append(f"{name}.{c}: column in model, missing from database")
        for c in sorted(m_cols.keys() & db_cols.keys()):
            mc, dc = m_cols[c], db_cols[c]
            if model_type(mc) != dc["type"]:
                problems.append(f"{name}.{c}: type model={model_type(mc)!r} db={dc['type']!r}")
            if mc.nullable != dc["nullable"]:
                problems.append(f"{name}.{c}: nullable model={mc.nullable} db={dc['nullable']}")
            if (mc.computed is not None) != dc["generated"]:
                problems.append(f"{name}.{c}: generated model={mc.computed is not None} db={dc['generated']}")
            if model_default(mc) != dc["default"]:
                problems.append(f"{name}.{c}: default model={model_default(mc)!r} db={dc['default']!r}")

        db_pk = tuple(insp.get_pk_constraint(name, schema=SCHEMA)["constrained_columns"])
        m_pk = tuple(c.name for c in table.primary_key.columns)
        if set(db_pk) != set(m_pk):
            problems.append(f"{name}: primary key model={m_pk} db={db_pk}")

        m_fk, d_fk = _fk_tuples_model(table), _fk_tuples_db(insp, name)
        for fk in sorted(d_fk - m_fk, key=str):
            problems.append(f"{name}: foreign key in database, missing/different in model: {fk}")
        for fk in sorted(m_fk - d_fk, key=str):
            problems.append(f"{name}: foreign key in model, missing/different in database: {fk}")

        d_uq = {tuple(u["column_names"]) for u in insp.get_unique_constraints(name, schema=SCHEMA)}
        if _unique_model(table) != d_uq:
            problems.append(f"{name}: unique constraints model={_unique_model(table)} db={d_uq}")

        m_ck = sum(1 for c in table.constraints if isinstance(c, CheckConstraint))
        d_ck = len(insp.get_check_constraints(name, schema=SCHEMA))
        if m_ck != d_ck:
            problems.append(f"{name}: check constraints model={m_ck} db={d_ck}")

    for enum in enums:
        labels = list(
            conn.execute(
                text(
                    "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid "
                    "JOIN pg_namespace n ON n.oid = t.typnamespace "
                    "WHERE n.nspname = :s AND t.typname = :n ORDER BY e.enumsortorder"
                ),
                {"s": SCHEMA, "n": enum.name},
            ).scalars()
        )
        if labels != list(enum.enums):
            problems.append(f"enum {enum.name}: model={list(enum.enums)} db={labels}")

    return problems
