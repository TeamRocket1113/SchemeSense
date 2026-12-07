"""Scholarship combination check: conflict warnings and benefit estimates (CLAUDE.md rule 16).

* Never decides whether a combination is allowed or forbidden: a warning quotes the clause verbatim
  with its section and the official page, and names the other selected scholarships.
* Estimates are ranges built only from stated `amount`, `minimum_amount` and `maximum_amount`,
  grouped by (frequency, benefit_type). A missing bound stays missing. Rows flagged as a scheme
  outlay are listed apart and never used in a range.
* A combined range is derived only per identical (stated) frequency, only across scholarships that
  no conflict warning involves, and only when at least two such scholarships state an amount at that
  frequency. Amounts with different or unstated frequencies are never added together.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from app import disclaimers
from app.eligibility.explain import format_indian_number
from app.scholarships.index import ScholarshipIndex, StatedBenefit
from app.schemes.catalog import Catalog
from app.i18n.catalog import t
from app.schemes.detail import frequency_label, section_anchor

ESTIMATE_LABEL = "estimate"
COMBINED_LABEL = "Estimated combined range (derived)"   # fixed API label; `label_text` is translated
NOT_STATED = "Amount not stated in the source"
OUTLAY_NOTE = "Scheme outlay, not a per-person amount"
FREQUENCY_NOT_STATED = "frequency not stated"


def _rupees(x: float | None) -> str | None:
    return None if x is None else t("qty.INR", n=format_indian_number(x))


def range_text(lo: float | None, hi: float | None, frequency: str | None) -> str:
    """Rendered only from the stated bounds; a missing bound is never filled in. Figures are
    formatted by code and inserted into the language's template."""
    if lo is not None and hi is not None:
        s = _rupees(lo) if lo == hi else t("amount.range", lo=_rupees(lo), hi=_rupees(hi))
    elif hi is not None:
        s = t("amount.up_to", v=_rupees(hi))
    elif lo is not None:
        s = t("amount.at_least", v=_rupees(lo))
    else:  # pragma: no cover - ranges are only built from rows with a stated amount
        s = t("amount.not_stated")
    freq = frequency_label(frequency) or t("amount.frequency_not_stated")
    return t("amount.with_frequency", amount=s, frequency=freq)


def _low(b: StatedBenefit) -> float | None:
    return b.amount if b.amount is not None else b.minimum_amount


def _high(b: StatedBenefit) -> float | None:
    return b.amount if b.amount is not None else b.maximum_amount


def _bound(values: Sequence[float | None], pick) -> float | None:
    known = [v for v in values if v is not None]
    return pick(known) if known else None


def _ref(catalog: Catalog, sid: str) -> dict[str, Any]:
    m = catalog.schemes[sid]
    return {"scheme_id": sid, "scheme_name": m.scheme_name, "slug": m.slug}


def _source(catalog: Catalog, b: StatedBenefit) -> dict[str, Any]:
    slug = catalog.schemes[b.scheme_id].slug
    return {
        "benefit_id": b.benefit_id, "amount": b.amount, "minimum_amount": b.minimum_amount,
        "maximum_amount": b.maximum_amount, "original_source_sentence": b.original_source_sentence,
        "source_section_id": b.source_section_id,
        "anchor": section_anchor(slug, b.source_section_id) if b.source_section_id else None,
    }


def scheme_estimate(index: ScholarshipIndex, catalog: Catalog, sid: str) -> dict[str, Any]:
    rows = index.benefits.get(sid, ())
    usable = [b for b in rows if not b.is_scheme_outlay]
    groups: dict[tuple[str | None, str], list[StatedBenefit]] = defaultdict(list)
    for b in usable:
        groups[(b.frequency, b.benefit_type)].append(b)
    ranges = []
    for (freq, btype), items in groups.items():
        lo = _bound([_low(b) for b in items], min)
        hi = _bound([_high(b) for b in items], max)
        ranges.append({
            "frequency": freq, "benefit_type": btype, "min": lo, "max": hi,
            "label": ESTIMATE_LABEL, "text": range_text(lo, hi, freq),
            "sources": [_source(catalog, b) for b in items],
        })
    return {
        **_ref(catalog, sid),
        "official_info_url": catalog.schemes[sid].official_info_url,
        "amount_stated": bool(usable),
        "amount_note": None if usable else t("amount.not_stated"),
        "ranges": ranges,
        "outlay_items": [{**_source(catalog, b), "note": t("amount.outlay")}
                         for b in rows if b.is_scheme_outlay],
    }


def warnings_for(index: ScholarshipIndex, catalog: Catalog, scholarship_ids: Sequence[str]) -> list[dict[str, Any]]:
    """One warning per distinct clause sentence of each selected scholarship, when 2+ are selected."""
    if len(scholarship_ids) < 2:
        return []
    out = []
    for sid in scholarship_ids:
        others = [o for o in scholarship_ids if o != sid]
        seen: set[str] = set()
        for c in index.clauses.get(sid, ()):
            key = " ".join(c.clause_text.split()).casefold()
            if key in seen:
                continue
            seen.add(key)
            m = catalog.schemes[sid]
            other_names = ", ".join(catalog.schemes[o].scheme_name for o in others)
            out.append({
                "scheme_with_clause": _ref(catalog, sid),
                "other_schemes": [_ref(catalog, o) for o in others],
                "clause_type": c.clause_type,
                "benefit_values": list(c.benefit_values),
                "clause_text": c.clause_text,
                "condition_id": c.condition_id,
                "source_section_id": c.source_section_id,
                "anchor": section_anchor(m.slug, c.source_section_id) if c.source_section_id else None,
                "official_info_url": m.official_info_url,   # rule 11: from the database only
                # Scheme names and the clause stay in the official English wording.
                "message": t("scholarship.warning", scheme=m.scheme_name, clause=c.clause_text, others=other_names),
            })
    return out


def combined_ranges(estimates: Sequence[dict[str, Any]], involved: set[str]) -> list[dict[str, Any]]:
    by_freq: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in estimates:
        if e["scheme_id"] in involved:
            continue
        per_freq: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in e["ranges"]:
            if r["frequency"] is not None:            # unstated frequencies are never combined
                per_freq[r["frequency"]].append(r)
        for freq, rs in per_freq.items():
            by_freq[freq].append({"scheme_id": e["scheme_id"],
                                  "min": _bound([r["min"] for r in rs], min),
                                  "max": _bound([r["max"] for r in rs], max)})
    out = []
    for freq, parts in by_freq.items():
        if len(parts) < 2:
            continue
        lo = sum(p["min"] for p in parts) if all(p["min"] is not None for p in parts) else None
        hi = sum(p["max"] for p in parts) if all(p["max"] is not None for p in parts) else None
        if lo is None and hi is None:
            continue
        out.append({"frequency": freq, "min": lo, "max": hi, "label": COMBINED_LABEL,
                    "label_text": t("amount.combined_label"),
                    "text": range_text(lo, hi, freq), "scheme_ids": [p["scheme_id"] for p in parts]})
    return out


def combination(index: ScholarshipIndex, catalog: Catalog, scheme_ids: Sequence[str]) -> dict[str, Any]:
    ids = list(dict.fromkeys(scheme_ids))
    scholarships = [s for s in ids if index.is_scholarship(s)]
    warnings = warnings_for(index, catalog, scholarships)
    involved = {w["scheme_with_clause"]["scheme_id"] for w in warnings} | {
        o["scheme_id"] for w in warnings for o in w["other_schemes"]}
    estimates = [scheme_estimate(index, catalog, s) for s in scholarships]
    return {
        "scholarship_ids": scholarships,
        "non_scholarship_ids": [s for s in ids if not index.is_scholarship(s)],
        "warnings": warnings,
        "estimates": estimates,
        "combined": combined_ranges(estimates, involved),
        "combined_excluded_scheme_ids": [s for s in scholarships if s in involved],
        "disclaimers": {"estimate": disclaimers.get("benefit_estimate"), "data": disclaimers.get("data"),
                        "combination": disclaimers.get("scholarship_combination")},
    }
