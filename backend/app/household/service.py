"""Household evaluation (CLAUDE.md rule 15). No eligibility logic lives here: every member's merged
profile goes through the ordinary engine, and the views below only regroup those results.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from app.eligibility.engine import EligibilityEngine
from app.eligibility.explain import attribute_label
from app.eligibility.followup import RANKING_SIZE, unknown_counts
from app.eligibility.models import EligibilityStatus, Profile, SchemeResult
from app.eligibility.questions import input_cost, is_structured, question
from app.household.models import SHARED_ATTRIBUTES, HouseholdMember
from app.i18n.catalog import t

LIKELY = (EligibilityStatus.ELIGIBLE, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED)


def combined_view(members: Sequence[HouseholdMember],
                  results: Mapping[str, Mapping[str, SchemeResult]]) -> list[dict[str, Any]]:
    """For each scheme at least one member is likely or possibly eligible for: which members.

    Order: most members likely eligible, then most members possibly eligible, then name.
    """
    rows: dict[str, dict[str, Any]] = {}
    for m in members:
        for sid, r in results[m.member_id].items():
            if r.status in LIKELY:
                kind = "likely_eligible"
            elif r.status == EligibilityStatus.POSSIBLY_ELIGIBLE:
                kind = "possibly_eligible"
            else:
                continue
            row = rows.setdefault(sid, {"scheme_id": sid, "scheme_name": r.scheme_name,
                                        "likely_eligible": [], "possibly_eligible": []})
            row[kind].append({"member_id": m.member_id, "label": m.label, "status": r.status})
    out = list(rows.values())
    out.sort(key=lambda x: (-len(x["likely_eligible"]), -len(x["possibly_eligible"]), x["scheme_name"]))
    return out


def follow_up(members: Sequence[HouseholdMember], profiles: Mapping[str, Profile],
              results: Mapping[str, Mapping[str, SchemeResult]],
              skipped: Collection[tuple[str | None, str]] = ()) -> dict[str, Any]:
    """Household follow-up (rule 15): the structured attribute unknown in the most POSSIBLY_ELIGIBLE
    (member, scheme) pairs.

    Per member the count is the same counter as the single-profile follow-up. A shared attribute
    is asked once for the household and counts the pairs of every member that has no value for it
    (members who override it are already answered); any other attribute is asked for one named
    member. Attributes a member already has, and skipped ones, are excluded, as for one profile.
    `skipped` holds (member_id, attribute); member_id None skips the household-level question.
    Ties: cheaper question first, then household-level before member-level, then attribute name,
    then member order.
    """
    counts: Counter[tuple[str | None, str]] = Counter()
    for m in members:
        prof = profiles[m.member_id].to_engine_dict()
        for attr, n in unknown_counts(results[m.member_id]).items():
            if not is_structured(attr) or prof.get(attr) is not None:
                continue
            key = (None, attr) if attr in SHARED_ATTRIBUTES else (m.member_id, attr)
            counts[key] += n
    order = {m.member_id: i for i, m in enumerate(members)}
    labels = {m.member_id: m.label for m in members}
    ranked = [(k, n) for k, n in counts.items() if k not in skipped]
    ranked.sort(key=lambda kn: (-kn[1], input_cost(kn[0][1]), kn[0][0] is not None, kn[0][1],
                                order.get(kn[0][0], -1)))

    def entry(key: tuple[str | None, str], n: int) -> dict[str, Any]:
        mid, attr = key
        return {"attribute": attr, "label": attribute_label(attr),
                "level": "shared" if mid is None else "member",
                "member_id": mid, "member_label": labels.get(mid) if mid else None, "count": n}

    q = None
    if ranked:
        (mid, attr), n = ranked[0]
        who = t("household.who_household") if mid is None else labels[mid]
        q = {**question(attr), "level": "shared" if mid is None else "member",
             "member_id": mid, "member_label": labels.get(mid) if mid else None,
             "resolves_count": n,
             "why_text": t(f"household.why.{'one' if n == 1 else 'many'}", who=who, n=n)}
    possibly = sum(r.status == EligibilityStatus.POSSIBLY_ELIGIBLE
                   for res in results.values() for r in res.values())
    return {"question": q, "ranking": [entry(k, n) for k, n in ranked[:RANKING_SIZE]],
            "possibly_eligible_pairs": possibly, "done": q is None}


def attach_members(body: dict[str, Any], selections: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """Add member ids to a merged checklist body (from app.api.schemes.checklist_body).

    `selections` are (member_id, scheme_id) pairs. Each scheme entry in `required_by` gets the
    members who pursue it, and each item gets the flat list of member + scheme pairs needing it.
    """
    by_scheme: dict[str, list[str]] = {}
    for mid, sid in selections:
        by_scheme.setdefault(sid, [])
        if mid not in by_scheme[sid]:
            by_scheme[sid].append(mid)
    for item in body["items"]:
        pairs = []
        for rb in item["required_by"]:
            rb["member_ids"] = by_scheme[rb["scheme_id"]]
            pairs += [{"member_id": mid, "scheme_id": rb["scheme_id"], "scheme_name": rb["scheme_name"],
                       "requirement_type": rb["requirement_type"]} for mid in rb["member_ids"]]
        item["needed_by"] = pairs
        item["member_ids"] = list(dict.fromkeys(p["member_id"] for p in pairs))
    for s in body["schemes"]:
        s["member_ids"] = by_scheme[s["scheme_id"]]
    return body


def evaluate_members(engine: EligibilityEngine, profiles: Mapping[str, Profile],
                     scheme_ids: list[str] | None = None) -> dict[str, dict[str, SchemeResult]]:
    """Run the engine once per member, exactly as for a single profile."""
    return {mid: engine.evaluate_all(p, scheme_ids=scheme_ids) for mid, p in profiles.items()}
