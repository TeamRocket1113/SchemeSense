"""Chat actions, built by code from database records only (CLAUDE.md rule 11).

No action is ever derived from LLM text. External URLs come from `schemes.apply_url`,
`schemes.official_info_url` or `scheme_sources.source_url`; everything else is an internal
route. At most four actions per message, most relevant first.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.db import SCHEMA
from app.eligibility.explain import attribute_label, format_value
from app.i18n.catalog import t
from app.schemes.catalog import Catalog
from app.vocab import PROFILE_FIELDS

MAX_ACTIONS = 4
OFFICIAL_SOURCE_TYPES = ("official_website", "scheme_details", "guidelines")


def open_scheme(catalog: Catalog, scheme_id: str, section_id: str | None = None) -> dict[str, Any]:
    m = catalog.schemes[scheme_id]
    href = f"/schemes/{m.slug}" + (f"#{section_id}" if section_id else "")
    label = (t("action.open_scheme", scheme=m.scheme_name) if section_id is None
             else t("action.open_cited", scheme=m.scheme_name))
    return {"type": "open_scheme", "label": label, "slug": m.slug, "section_id": section_id,
            "scheme_id": scheme_id, "href": href}


def official(conn: Connection, catalog: Catalog, scheme_id: str) -> dict[str, Any] | None:
    """`schemes.official_info_url`, else the first official/guideline row in `scheme_sources`."""
    m = catalog.schemes[scheme_id]
    url, key = m.official_info_url, "action.official"
    if not url:
        row = conn.execute(text(
            f"SELECT source_url, source_type FROM {SCHEMA}.scheme_sources "
            f"WHERE scheme_id = :s AND source_type = ANY(:t) AND url_syntax_valid "
            f"ORDER BY is_official DESC, array_position(CAST(:t AS text[]), source_type), link_order, source_id LIMIT 1"),
            {"s": scheme_id, "t": list(OFFICIAL_SOURCE_TYPES)}).first()
        if row is None:
            return None
        url = row.source_url
        key = "action.guidelines" if row.source_type == "guidelines" else "action.official"
    return {"type": "open_official", "label": t(key, scheme=m.scheme_name), "url": url, "scheme_id": scheme_id}


def apply(catalog: Catalog, scheme_id: str) -> dict[str, Any] | None:
    m = catalog.schemes[scheme_id]
    if not m.apply_url:
        return None
    return {"type": "apply", "label": t("action.apply", scheme=m.scheme_name), "url": m.apply_url, "scheme_id": scheme_id}


def apply_or_official(conn: Connection, catalog: Catalog, scheme_id: str) -> dict[str, Any] | None:
    return apply(catalog, scheme_id) or official(conn, catalog, scheme_id)


def view_eligibility(catalog: Catalog, scheme_id: str) -> dict[str, Any]:
    m = catalog.schemes[scheme_id]
    return {"type": "view_eligibility", "label": t("action.view_eligibility"), "scheme_id": scheme_id,
            "href": f"/schemes/{m.slug}?tab=eligibility"}


def add_to_checklist(catalog: Catalog, scheme_id: str) -> dict[str, Any]:
    m = catalog.schemes[scheme_id]
    return {"type": "add_to_checklist", "label": t("action.add_checklist", scheme=m.scheme_name), "scheme_id": scheme_id}


def open_checklist() -> dict[str, Any]:
    return {"type": "open_checklist", "label": t("action.open_checklist"), "href": "/checklist"}


def run_what_if(attribute: str, value: Any, value_text: str | None = None) -> dict[str, Any]:
    vt = value_text or format_value(value)
    return {"type": "run_what_if", "label": t("action.what_if", label=attribute_label(attribute), value=vt),
            "attribute": attribute, "value": value, "href": "/results?whatif=1"}


def answer_follow_up(attribute: str) -> dict[str, Any]:
    assert attribute in PROFILE_FIELDS
    return {"type": "answer_follow_up", "label": t("action.follow_up", label=attribute_label(attribute)), "attribute": attribute,
            "href": "/profile"}


def search(query: str, filters: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"type": "search", "label": t("action.search"), "query": query[:300], "filters": filters or {},
            "href": "/schemes"}


def finalize(actions: Iterable[dict[str, Any] | None]) -> list[dict[str, Any]]:
    """Drop empties and duplicates, keep order (most relevant first), cap at MAX_ACTIONS."""
    out, seen = [], set()
    for a in actions:
        if not a:
            continue
        key = (a["type"], a.get("scheme_id"), a.get("section_id"), a.get("url"), a.get("attribute"),
               str(a.get("value")), a.get("query"))
        if key in seen:
            continue
        seen.add(key)
        out.append(a)
        if len(out) == MAX_ACTIONS:
            break
    return out


def database_urls(conn: Connection, urls: Iterable[str]) -> set[str]:
    """The subset of `urls` present in schemes.apply_url / official_info_url / scheme_sources."""
    urls = list(set(urls))
    if not urls:
        return set()
    return set(conn.execute(text(
        f"SELECT u FROM unnest(CAST(:u AS text[])) AS u WHERE EXISTS ("
        f"  SELECT 1 FROM {SCHEMA}.schemes s WHERE s.apply_url = u OR s.official_info_url = u"
        f") OR EXISTS (SELECT 1 FROM {SCHEMA}.scheme_sources r WHERE r.source_url = u)"), {"u": urls}).scalars())


def enforce_database_urls(conn: Connection, actions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Last line of defence: drop any action whose URL is not a database value."""
    ok = database_urls(conn, [a["url"] for a in actions if a.get("url")])
    return [a for a in actions if not a.get("url") or a["url"] in ok]
