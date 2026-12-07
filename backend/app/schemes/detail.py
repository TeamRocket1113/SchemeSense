"""Scheme listing and scheme detail (CLAUDE.md rules 11-13).

Links come only from `schemes` and `scheme_sources`: the Apply link is `schemes.apply_url` when it
is not null, otherwise the primary action is "Official page" with `official_info_url`.
`application_deadline` is never shown; schemes whose text mentions a date get a note that links to
the official page instead. Every section is addressable as /schemes/{slug}#{section_id}.
"""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app import disclaimers
from app.db import SCHEMA
from app.eligibility.explain import format_indian_number
from app.i18n.catalog import t, t_opt
from app.schemes.catalog import Catalog, SchemeMeta
from app.schemes.checklist import group_steps, load_document_rows, load_steps, merge_documents
from app.schemes.labels import source_type_label, verification_badge

SECTION_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")   # safe as an HTML id and URL fragment
SECTION_TYPE_ORDER = ("description", "eligibility", "benefits", "application_process", "documents", "faq")
OUTLAY_FLAG = "scheme_outlay_or_implausible_amount_not_a_per_beneficiary_benefit"

APPLICATION_TYPES = ("application_portal", "application_form")
SOURCE_GROUPS: dict[str, tuple[str, ...]] = {
    # group -> source types, in display order
    "official": ("official_website", "scheme_details"),
    "application": APPLICATION_TYPES,
    "guidelines": ("guidelines", "user_manual", "citizen_charter"),
    "help": ("faq", "contact", "grievance"),
    "other": ("news_or_press", "other", "unlabelled"),
}
_GROUP_OF = {t: g for g, types in SOURCE_GROUPS.items() for t in types}

FREQUENCY_LABELS = {"monthly": "per month", "annual": "per year", "one_time": "one time", "daily": "per day",
                    "quarterly": "per quarter", "per_semester": "per semester"}


def section_anchor(slug: str, section_id: str) -> str:
    return f"/schemes/{slug}#{section_id}"


def links_for(m: SchemeMeta) -> dict[str, Any]:
    """Primary action per rule 11: Apply only from schemes.apply_url; otherwise the official page."""
    if m.apply_url:
        primary = {"kind": "apply", "label": t("link.apply"), "url": m.apply_url}
    elif m.official_info_url:
        primary = {"kind": "official", "label": t("link.official"), "url": m.official_info_url}
    else:
        primary = None
    return {"apply_url": m.apply_url, "official_info_url": m.official_info_url, "primary_action": primary}


def deadline_note(m: SchemeMeta) -> dict[str, Any] | None:
    """Rule 13: never a date; a note linking to the official page when the text mentions dates."""
    if not m.application_text_mentions_date:
        return None
    return {"text": disclaimers.get("deadline_note"), "url": m.official_info_url}


def _num(v: Any) -> float | None:
    if v is None:
        return None
    return float(v) if isinstance(v, Decimal) else v


def _split_pipe(v: str | None) -> list[str]:
    return [p for p in (v or "").split("|") if p]


def _amount_text(b: dict[str, Any]) -> str | None:
    """Rendered only from stated amount fields; None when no amount is stated."""
    amt, lo, hi = b["amount"], b["minimum_amount"], b["maximum_amount"]
    rs = lambda x: t("qty.INR", n=format_indian_number(x))  # noqa: E731
    if amt is not None:
        s = rs(amt)
    elif lo is not None and hi is not None:
        s = t("amount.range", lo=rs(lo), hi=rs(hi))
    elif hi is not None:
        s = t("amount.up_to", v=rs(hi))
    elif lo is not None:
        s = t("amount.at_least", v=rs(lo))
    else:
        return None
    freq = frequency_label(b["frequency"])
    return t("amount.with_frequency", amount=s, frequency=freq) if freq else s


def frequency_label(frequency: str | None) -> str | None:
    if not frequency or frequency not in FREQUENCY_LABELS:
        return None
    return t(f"frequency.{frequency}")


def category_display(value: str, display: str) -> str:
    return t_opt(f"category.{value}", display)


# -------------------------------------------------------------------------------------- listing
def list_schemes(conn: Connection, catalog: Catalog, *, q: str | None, state: str | None, include_central: bool,
                 level: str | None, category_values: list[str], applicant_class: str | None,
                 page: int, page_size: int) -> dict[str, Any]:
    where, params = [], {}
    if q:
        pat = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        params["pat"] = pat
        where.append("(s.scheme_name ILIKE :pat OR s.short_title ILIKE :pat OR s.tags ILIKE :pat "
                     "OR s.brief_description ILIKE :pat)")
    if state:
        params["state"] = state
        where.append("(s.state = :state OR s.state = 'Pan India')" if include_central and state != "Pan India"
                     else "s.state = :state")
    if level:
        params["level"] = level
        where.append("s.level = :level")
    if category_values:
        params["cats"] = category_values
        where.append(f"EXISTS (SELECT 1 FROM {SCHEMA}.scheme_categories c WHERE c.scheme_id = s.scheme_id "
                     f"AND c.mapping_type = 'category' AND c.value_normalized = ANY(:cats))")
    if applicant_class:
        params["ac"] = applicant_class
        where.append(":ac = ANY(string_to_array(coalesce(s.applicant_classes, ''), '|'))")
    sql_where = ("WHERE " + " AND ".join(where)) if where else ""
    order = "(s.scheme_name ILIKE :pat) DESC, s.scheme_name, s.scheme_id" if q else "s.scheme_name, s.scheme_id"
    params.update(limit=page_size, offset=(page - 1) * page_size)
    rows = conn.execute(text(
        f"SELECT s.scheme_id, s.short_title, s.brief_description, s.applicant_classes, "
        f"s.evaluate_for_individual_profile, s.verification_status::text AS verification_status, "
        f"count(*) OVER () AS total "
        f"FROM {SCHEMA}.schemes s {sql_where} ORDER BY {order} LIMIT :limit OFFSET :offset"
    ), params).all()
    total = rows[0].total if rows else conn.execute(
        text(f"SELECT count(*) FROM {SCHEMA}.schemes s {sql_where}"),
        {k: v for k, v in params.items() if k not in ("limit", "offset")}).scalar_one()
    items = []
    for r in rows:
        m = catalog.schemes[r.scheme_id]
        items.append({
            "scheme_id": m.scheme_id, "slug": m.slug, "scheme_name": m.scheme_name, "short_title": r.short_title,
            "state": m.state, "level": m.level, "categories": [category_display(c.value, c.display) for c in m.categories],
            "brief_description": r.brief_description,
            "applicant_classes": _split_pipe(r.applicant_classes),
            "evaluate_for_individual_profile": r.evaluate_for_individual_profile,
            "verification_status": r.verification_status,
            **links_for(m),
            "deadline_note": deadline_note(m),
        })
    return {"items": items, "total": total, "page": page, "page_size": page_size}


# --------------------------------------------------------------------------------------- detail
def scheme_detail(conn: Connection, catalog: Catalog, scheme_id: str) -> dict[str, Any]:
    m = catalog.schemes[scheme_id]
    s = conn.execute(text(f"SELECT *, verification_status::text AS vs FROM {SCHEMA}.schemes WHERE scheme_id = :id"),
                     {"id": scheme_id}).mappings().one()

    sections = [dict(r._mapping) for r in conn.execute(text(
        f"SELECT section_id, section_type, section_title, section_order, cleaned_text, language "
        f"FROM {SCHEMA}.scheme_sections WHERE scheme_id = :id ORDER BY section_id"
    ), {"id": scheme_id})]
    sections.sort(key=lambda x: (SECTION_TYPE_ORDER.index(x["section_type"]), x["section_order"], x["section_id"]))
    for sec in sections:
        sec["anchor"] = section_anchor(m.slug, sec["section_id"])
    by_type: dict[str, list[str]] = defaultdict(list)
    for sec in sections:
        by_type[sec["section_type"]].append(sec["section_id"])

    benefits = []
    for r in conn.execute(text(
        f"SELECT * FROM {SCHEMA}.scheme_benefits WHERE scheme_id = :id ORDER BY benefit_order, benefit_id"
    ), {"id": scheme_id}).mappings():
        b = {k: _num(r[k]) for k in ("amount", "minimum_amount", "maximum_amount", "percentage",
                                     "interest_rate", "confidence")}
        flags = _split_pipe(r["extraction_flags"])
        outlay = OUTLAY_FLAG in flags
        b.update({
            "benefit_id": r["benefit_id"], "benefit_order": r["benefit_order"], "benefit_type": r["benefit_type"],
            "is_monetary": r["is_monetary"], "frequency": r["frequency"], "duration": r["duration"],
            "currency": r["currency"], "amounts_mentioned": r["amounts_mentioned"],
            "amount_basis": r["amount_basis"], "conditions": r["conditions"],
            "benefit_text": r["benefit_text"], "original_source_sentence": r["original_source_sentence"],
            "source_section_id": r["source_section_id"], "extraction_flags": flags,
            "is_scheme_outlay": outlay,
        })
        b["amount_stated"] = any(b[k] is not None for k in ("amount", "minimum_amount", "maximum_amount"))
        b["amount_text"] = None if outlay else _amount_text(b)
        benefits.append(b)

    steps = load_steps(conn, [scheme_id]).get(scheme_id, [])
    doc_rows = load_document_rows(conn, [scheme_id])
    documents = merge_documents(doc_rows, {scheme_id: m.scheme_name}, {scheme_id: m.slug}, [scheme_id])

    faqs = [{
        "faq_id": r.faq_id, "faq_order": r.faq_order, "question": r.question, "answer": r.answer,
        "pair_status": r.pair_status, "section_id": r.section_id, "anchor": section_anchor(m.slug, r.section_id),
    } for r in conn.execute(text(
        f"SELECT faq_id, faq_order, question, answer, pair_status, section_id FROM {SCHEMA}.scheme_faqs "
        f"WHERE scheme_id = :id ORDER BY faq_order, faq_id"
    ), {"id": scheme_id})]

    sources: dict[str, list[dict[str, Any]]] = {g: [] for g in SOURCE_GROUPS}
    for r in conn.execute(text(
        f"SELECT source_id, source_label, source_url, source_domain, source_type, file_format, is_official, "
        f"is_application_link, url_syntax_valid, source_status, link_order FROM {SCHEMA}.scheme_sources "
        f"WHERE scheme_id = :id ORDER BY is_official DESC, link_order, source_id"
    ), {"id": scheme_id}).mappings():
        group = "application" if r["is_application_link"] else _GROUP_OF.get(r["source_type"], "other")
        sources[group].append({**dict(r), "type_label": source_type_label(r["source_type"])})

    return {
        "scheme_id": scheme_id,
        "slug": m.slug,
        "scheme_name": m.scheme_name,
        "short_title": s["short_title"],
        "state": m.state,
        "state_type": s["state_type"],
        "level": m.level,
        "department": s["department"],
        "categories": [{"value": c.value, "display": category_display(c.value, c.display)} for c in m.categories],
        "subcategories": _split_pipe(s["subcategories"]),
        "tags": _split_pipe(s["tags"]),
        "applicant_classes": _split_pipe(s["applicant_classes"]),
        "evaluate_for_individual_profile": s["evaluate_for_individual_profile"],
        "verification_badge": verification_badge(s["vs"]),
        "links": links_for(m),
        "deadline_note": deadline_note(m),
        "overview": {
            "brief_description": s["brief_description"],
            "description": s["description"],
            "target_beneficiaries": s["target_beneficiaries"],
            "section_ids": by_type["description"],
        },
        "benefits": {
            "items": benefits,
            "states_rupee_amount": bool(s["benefit_states_rupee_amount"]),
            "section_ids": by_type["benefits"],
        },
        "eligibility": {
            "condition_count": s["eligibility_condition_count"],
            "structured_count": s["eligibility_structured_count"],
            "self_declaration_count": s["eligibility_self_declaration_count"],
            "complexity": s["eligibility_complexity"],
            "section_ids": by_type["eligibility"],
        },
        "application": {
            "modes": s["application_modes"],
            "submission_authority_text": s["submission_authority_text"],
            "by_mode": group_steps(steps),
            "section_ids": by_type["application_process"],
        },
        "documents": {"items": documents, "section_ids": by_type["documents"]},
        "faqs": faqs,
        "sources": sources,
        "sections": sections,
        "disclaimers": {"data": disclaimers.get("data")},
    }


def section_detail(conn: Connection, catalog: Catalog, section_id: str) -> dict[str, Any] | None:
    r = conn.execute(text(
        f"SELECT section_id, scheme_id, section_type, section_title, section_order, cleaned_text, language "
        f"FROM {SCHEMA}.scheme_sections WHERE section_id = :id"
    ), {"id": section_id}).mappings().one_or_none()
    if r is None:
        return None
    m = catalog.schemes[r["scheme_id"]]
    return {**dict(r), "slug": m.slug, "scheme_name": m.scheme_name, "anchor": section_anchor(m.slug, section_id)}
