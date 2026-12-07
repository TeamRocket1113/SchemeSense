"""Application readiness checklist (CLAUDE.md rule 12, feature C4).

Documents are merged across the selected schemes by `checklist_key`; only rows with
`include_in_checklist = true` are used. One item per key, one `required_by` entry per scheme.
Tick boxes only: nothing here collects or stores documents.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.db import SCHEMA
from app.i18n.context import use_lang
from app.schemes.labels import document_label

REQUIREMENT_ORDER = ("mandatory", "conditional", "optional")
_RANK = {r: i for i, r in enumerate(REQUIREMENT_ORDER)}

MODE_ORDER = ("online", "offline", "unspecified")
ENTRY_KIND_ORDER = ("step", "description", "note", "contact", "tracking")


def strongest(levels: Iterable[str]) -> str:
    return min(levels, key=_RANK.__getitem__)


def _unique(values: Iterable[Any]) -> list[Any]:
    """Distinct non-empty values, first-seen order."""
    seen: dict[Any, None] = {}
    for v in values:
        if v not in (None, "") and v not in seen:
            seen[v] = None
    return list(seen)


def _split_pipe(v: str | None) -> list[str]:
    return [p for p in (v or "").split("|") if p]


def load_document_rows(conn: Connection, scheme_ids: Sequence[str]) -> list[dict[str, Any]]:
    rows = conn.execute(text(
        f"SELECT document_id, scheme_id, document_name, normalized_document_type, alternative_document_types, "
        f"satisfies_with_any_one, requirement_type, applicable_condition, context_heading, "
        f"original_source_sentence, source_section_id, checklist_key "
        f"FROM {SCHEMA}.documents_required "
        f"WHERE include_in_checklist AND scheme_id = ANY(:ids) ORDER BY scheme_id, document_id"
    ), {"ids": list(scheme_ids)})
    return [dict(r._mapping) for r in rows]


def merge_documents(rows: Sequence[dict[str, Any]], scheme_names: dict[str, str],
                    scheme_slugs: dict[str, str], scheme_order: Sequence[str]) -> list[dict[str, Any]]:
    """Merge document rows into one item per checklist_key.

    Ordering: strongest requirement level (mandatory, conditional, optional), then the number of
    schemes that need the item (most first), then the display name.
    """
    by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_key[r["checklist_key"]].append(r)
    position = {sid: i for i, sid in enumerate(scheme_order)}

    items = []
    for key, krows in by_key.items():
        per_scheme: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in krows:
            per_scheme[r["scheme_id"]].append(r)
        required_by = []
        for sid in sorted(per_scheme, key=lambda s: position.get(s, len(position))):
            srows = per_scheme[sid]
            required_by.append({
                "scheme_id": sid,
                "scheme_name": scheme_names[sid],
                "slug": scheme_slugs[sid],
                "requirement_type": strongest(r["requirement_type"] for r in srows),
                "requirement_types": sorted({r["requirement_type"] for r in srows}, key=_RANK.__getitem__),
                "document_names": _unique(r["document_name"] for r in srows),
                "applicable_conditions": _unique(r["applicable_condition"] for r in srows),
                "satisfies_with_any_one": any(r["satisfies_with_any_one"] for r in srows),
                "source_section_ids": _unique(r["source_section_id"] for r in srows),
                "document_ids": [r["document_id"] for r in srows],
            })
        alt_keys = _unique(a for r in krows if r["satisfies_with_any_one"]
                           for a in _split_pipe(r["alternative_document_types"]) if a != key)
        level = strongest(e["requirement_type"] for e in required_by)
        items.append({
            "checklist_key": key,
            "display_name": document_label(key),
            "requirement_level": level,
            "requirement_types": sorted({r["requirement_type"] for r in krows}, key=_RANK.__getitem__),
            "scheme_count": len(required_by),
            "required_by": required_by,
            "satisfies_with_any_one": any(r["satisfies_with_any_one"] for r in krows),
            "alternatives": [{"checklist_key": a, "display_name": document_label(a)} for a in alt_keys],
            "applicable_conditions": _unique(r["applicable_condition"] for r in krows),
            "example_wording": _unique(r["document_name"] for r in krows)[:3],
            "source_section_ids": _unique(r["source_section_id"] for r in krows),
        })
    # Ties break on the English name, so the order is the same in every display language.
    with use_lang("en"):
        english_name = {it["checklist_key"]: document_label(it["checklist_key"]).casefold() for it in items}
    items.sort(key=lambda it: (_RANK[it["requirement_level"]], -it["scheme_count"], english_name[it["checklist_key"]]))
    return items


def load_steps(conn: Connection, scheme_ids: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    rows = conn.execute(text(
        f"SELECT step_id, scheme_id, application_mode, sub_heading, entry_kind, step_number, original_marker, "
        f"step_text, step_detail, contains_url, mentions_date, source_section_id "
        f"FROM {SCHEMA}.scheme_application_steps WHERE scheme_id = ANY(:ids) ORDER BY scheme_id, step_number"
    ), {"ids": list(scheme_ids)})
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        out[r.scheme_id].append(dict(r._mapping))
    return out


def group_steps(steps: Sequence[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """{mode: {entry_kind: [step, ...]}} with only the modes and kinds that occur, in a fixed order."""
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for s in steps:
        mode = s["application_mode"] or "unspecified"
        kind = s["entry_kind"] or "step"
        grouped[mode][kind].append({
            "step_id": s["step_id"], "step_number": s["step_number"], "original_marker": s["original_marker"],
            "sub_heading": s["sub_heading"], "step_text": s["step_text"], "step_detail": s["step_detail"],
            "contains_url": bool(s["contains_url"]), "mentions_date": bool(s["mentions_date"]),
            "source_section_id": s["source_section_id"],
        })

    def order(keys: Iterable[str], preferred: Sequence[str]) -> list[str]:
        return sorted(keys, key=lambda k: (preferred.index(k) if k in preferred else len(preferred), k))

    return {m: {k: grouped[m][k] for k in order(grouped[m], ENTRY_KIND_ORDER)}
            for m in order(grouped, MODE_ORDER)}
