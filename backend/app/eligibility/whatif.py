"""What-if simulator (CLAUDE.md rule 8).

Every number reported here comes from re-running the deterministic engine on a modified copy
of the profile. Nothing is estimated: a suggestion's "N schemes" is the count of schemes whose
status actually changed in that re-run.

Relation to reference/engine.py:
- `what_if` with one change returns the same status changes as `Engine.what_if` (parity-tested).
  It also accepts several changes at once. The changed profile is evaluated over exactly the
  base scheme set; the reference raises KeyError when a change of `state` filters some of those
  out, so here the set is kept fixed (restrict_to_state=False on the re-run). With an unchanged
  state the two are identical.
- `suggestions` uses the reference's candidate rule for numeric thresholds (<= and >= use the
  limit, < uses limit - 1), with two additions: land limits stated in acres are converted to
  hectares (the profile unit), and `education_level >= X` proposes X (rule 8 names education
  level). The reference re-runs only the 8 candidates that target the most failed conditions;
  here every candidate is re-run and the 8 that move the most schemes are kept (rule 8 ranks by
  schemes moved). Candidates on fixed attributes are returned separately. Candidates that move
  no scheme, or no more schemes than a value closer to the user's own, are left out.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from typing import Any

from app import disclaimers
from app.eligibility.engine import EligibilityEngine
from app.eligibility.explain import attribute_label, condition_view, format_quantity, format_user_value, format_value
from app.eligibility.models import EligibilityStatus, SchemeResult
from app.i18n.catalog import t
from app.i18n.context import current_lang
from app.vocab import EDU_RANK, FIXED_ATTRIBUTES, PROFILE_FIELDS, UNIT_TO_HECTARE

LIKELY = frozenset({EligibilityStatus.ELIGIBLE, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED})
NOT_ELIGIBLE = EligibilityStatus.NOT_ELIGIBLE
POSSIBLY = EligibilityStatus.POSSIBLY_ELIGIBLE

MAX_SUGGESTIONS = 8   # returned per list (changeable / fixed); every candidate is re-run first

FIXED_NOTE = ("This is a fixed fact about a person. It is shown only to explain how the rule works, "
              "not as something to change.")

Results = Mapping[str, SchemeResult]


# ------------------------------------------------------------------------------------ what-if
def apply_changes(profile: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of the engine profile with `changes` substituted. A None value removes the attribute
    (it becomes unknown)."""
    p = dict(profile)
    for a, v in changes.items():
        if v is None:
            p.pop(a, None)
        else:
            p[a] = v
    return p


def status_changes(base: Results, new: Results) -> list[tuple[SchemeResult, SchemeResult]]:
    return [(base[k], new[k]) for k in base if base[k].status != new[k].status]


def flipped_conditions(before: SchemeResult, after: SchemeResult) -> list[dict[str, Any]]:
    """Condition rows whose result differs between the two evaluations, in tree order."""
    old = {t.condition_id: t.result for t in before.trace}
    out = []
    for t in after.trace:
        prev = old.get(t.condition_id)
        if prev is not None and prev != t.result:
            v = condition_view(t)
            out.append({
                "condition_id": t.condition_id, "attribute": t.attribute, "attribute_label": v["attribute_label"],
                "requirement_text": v["requirement_text"], "is_mandatory": t.is_mandatory,
                "before": prev, "after": t.result, "line": v["line"],
                "original_source_sentence": t.original_source_sentence, "source_section_id": t.source_section_id,
            })
    return out


def summarise(pairs: list[tuple[SchemeResult, SchemeResult]]) -> dict[str, Any]:
    moved_out = [(b, a) for b, a in pairs if b.status == NOT_ELIGIBLE and a.status in LIKELY | {POSSIBLY}]
    transitions = Counter(f"{b.status.value}->{a.status.value}" for b, a in pairs)
    return {
        "schemes_changed": len(pairs),
        "no_longer_failing": len(moved_out),
        "to_likely": sum(a.status in LIKELY for _, a in moved_out),
        "to_possibly": sum(a.status == POSSIBLY for _, a in moved_out),
        "newly_failing": sum(a.status == NOT_ELIGIBLE and b.status != NOT_ELIGIBLE for b, a in pairs),
        "transitions": dict(sorted(transitions.items())),
    }


_ATTR_INDEX: dict[int, tuple[object, dict[str, frozenset[str]]]] = {}


def schemes_using(engine: EligibilityEngine, attribute: str) -> frozenset[str]:
    """Scheme ids with at least one condition on `attribute` (built once per rulebook)."""
    rb = engine.rb
    hit = _ATTR_INDEX.get(id(rb))
    if hit is None or hit[0] is not rb:
        idx: dict[str, set[str]] = {}
        for g in rb.groups.values():
            for c in g.conditions:
                idx.setdefault(c.attribute, set()).add(g.scheme_id)
        hit = (rb, {a: frozenset(ids) for a, ids in idx.items()})
        _ATTR_INDEX[id(rb)] = hit
    return hit[1].get(attribute, frozenset())


def run_what_if(engine: EligibilityEngine, profile: Mapping[str, Any], changes: Mapping[str, Any],
                base: Results | None = None) -> tuple[Results, Results]:
    """(base results, results with the changes) over the same scheme set.

    Only schemes with a condition on a changed attribute are re-evaluated; every other scheme's
    conditions see identical values, so its result is the base result (equal to a full re-run,
    which tests/scenarios check)."""
    if base is None:
        base = engine.evaluate_all(profile)
    touched: set[str] = set()
    for a in changes:
        touched |= schemes_using(engine, a)
    ids = [k for k in base if k in touched]
    new = dict(base)
    new.update(engine.evaluate_all(apply_changes(profile, changes), ids, restrict_to_state=False))
    return base, new


def what_if(engine: EligibilityEngine, profile: Mapping[str, Any], changes: Mapping[str, Any],
            base: Results | None = None) -> dict[str, Any]:
    base, new = run_what_if(engine, profile, changes, base)
    pairs = status_changes(base, new)
    order = {EligibilityStatus.ELIGIBLE: 0, EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED: 0,
             POSSIBLY: 1, NOT_ELIGIBLE: 2, EligibilityStatus.NOT_APPLICABLE: 3}
    pairs.sort(key=lambda ba: (order[ba[1].status], ba[1].scheme_name))
    return {
        "changes_applied": [_change_row(a, profile.get(a), v) for a, v in changes.items()],
        "evaluated_count": len(base),
        "scheme_changes": [{
            "scheme_id": b.scheme_id, "scheme_name": b.scheme_name,
            "before": b.status, "after": a.status,
            "flipped_conditions": flipped_conditions(b, a),
        } for b, a in pairs],
        "summary": summarise(pairs),
        "disclaimer": disclaimers.get("what_if"),
    }


def _value_text(attribute: str, value: Any) -> str | None:
    unit = PROFILE_FIELDS[attribute][1] if attribute in PROFILE_FIELDS else None
    return format_user_value(attribute, value, unit)


def _change_row(attribute: str, before: Any, after: Any) -> dict[str, Any]:
    return {
        "attribute": attribute, "attribute_label": attribute_label(attribute),
        "from": before, "to": after,
        "from_text": _value_text(attribute, before), "to_text": _value_text(attribute, after),
        "is_fixed_attribute": attribute in FIXED_ATTRIBUTES,
    }


# -------------------------------------------------------------------------------- suggestions
def _candidate(t) -> tuple[str, Any, str] | None:
    """(attribute, value that satisfies the failed condition, direction) or None."""
    if t.evaluation_mode != "profile_attribute":
        return None
    req, op, a = t.requirement, t.operator, t.attribute
    if a == "education_level" and op == "greater_than_or_equal" and isinstance(req, str):
        return (a, req, "at_least")
    if isinstance(req, bool) or not isinstance(req, (int, float)):
        return None
    if op not in ("less_than_or_equal", "greater_than_or_equal", "less_than"):
        return None
    value = req - 1 if op == "less_than" else req
    if a == "land_holding_area":
        unit = t.unit or "hectare"
        if unit not in UNIT_TO_HECTARE:
            return None   # local units have no fixed conversion
        value = value * UNIT_TO_HECTARE[unit]
    return (a, value, "at_least" if op == "greater_than_or_equal" else "at_most")


def suggestion_candidates(base: Results) -> Counter[tuple[str, Any, str]]:
    """Each candidate with the number of failed mandatory conditions it targets."""
    cands: Counter[tuple[str, Any, str]] = Counter()
    for r in base.values():
        for t in r.failed:
            c = _candidate(t)
            if c is not None:
                cands[c] += 1
    return cands


def _sentence(attribute: str, value_text: str, direction: str, n: int, likely: int, possibly: int) -> str:
    label = attribute_label(attribute)
    if attribute == "education_level":
        cond = t("whatif.cond_edu", label=label, value=value_text)
    else:
        cond = t("whatif.cond_at_least" if direction == "at_least" else "whatif.cond_at_most",
                 label=label, value=value_text)
    if current_lang() == "en":
        cond = cond[0].lower() + cond[1:]   # mid-sentence in English
    parts = [t("whatif.part_likely", n=likely)] if likely else []
    if possibly:
        parts.append(t("whatif.part_possibly", n=possibly))
    return t(f"whatif.sentence.{'one' if n == 1 else 'many'}", cond=cond, n=n, parts=t("join.sep").join(parts))


def fixed_note() -> str:
    return t("whatif.fixed_note")


def _failing_on(base: Results) -> dict[str, list[str]]:
    """attribute -> NOT_ELIGIBLE scheme ids with a failed mandatory condition on it."""
    out: dict[str, list[str]] = {}
    for sid, r in base.items():
        if r.status == NOT_ELIGIBLE:
            for a in dict.fromkeys(t.attribute for t in r.failed):
                out.setdefault(a, []).append(sid)
    return out


def _distance(a: str, current: Any, value: Any) -> float:
    if a == "education_level":
        return abs(EDU_RANK.get(value, 0) - EDU_RANK.get(current, 0))
    try:
        return abs(float(value) - float(current))
    except (TypeError, ValueError):
        return 0.0


def _ladder(scored: list[tuple], profile: Mapping[str, Any]) -> list[tuple]:
    """Drop dominated candidates. Per (attribute, direction), walk from the value closest to the
    user's own value outwards and keep a candidate only if it moves more schemes than every
    closer one: "at most ₹20,000" is not shown when "at most ₹72,000" moves the same schemes."""
    groups: dict[tuple[str, str], list[tuple]] = {}
    for row in scored:
        groups.setdefault((row[3], row[6]), []).append(row)
    kept = []
    for (a, _), rows in groups.items():
        rows.sort(key=lambda r: (_distance(a, profile.get(a), r[5]), r[0]))
        best = 0
        for r in rows:
            if -r[0] > best:
                kept.append(r)
                best = -r[0]
    return kept


def suggestions(engine: EligibilityEngine, profile: Mapping[str, Any],
                base: Results | None = None) -> dict[str, Any]:
    """Threshold values that would satisfy failed numeric conditions, ranked by schemes moved
    out of NOT_ELIGIBLE (engine re-runs, never estimates).

    Ranking pass: a FAIL result in three-valued logic is decided by its FAIL leaves alone (AND
    keeps a FAIL child, OR needs all children FAIL; by induction no change to a non-FAIL leaf
    can lift it). So a NOT_ELIGIBLE scheme can only leave NOT_ELIGIBLE when one of its failed
    conditions is on the changed attribute, and re-running just those schemes counts the moved
    schemes exactly. The kept suggestions are then re-run over every affected scheme, which also
    yields `newly_failing`; tests check both counts against a full re-evaluation.
    """
    if base is None:
        base = engine.evaluate_all(profile)
    failing_on = _failing_on(base)
    ranked = suggestion_candidates(base).most_common()
    out: dict[str, list[dict[str, Any]]] = {"changeable": [], "fixed": []}
    for kind, fixed in (("changeable", False), ("fixed", True)):
        scored = []
        for (a, value, direction), n_conditions in ranked:
            if (a in FIXED_ATTRIBUTES) != fixed:
                continue
            ids = failing_on.get(a, [])
            new = engine.evaluate_all(apply_changes(profile, {a: value}), ids, restrict_to_state=False)
            moved = [sid for sid in ids if new[sid].status in LIKELY | {POSSIBLY}]
            if moved:
                likely = sum(new[sid].status in LIKELY for sid in moved)
                scored.append((-len(moved), -likely, -n_conditions, a, str(value), value, direction, n_conditions))
        scored = _ladder(scored, profile)
        scored.sort(key=lambda x: x[:5])
        for *_, a, _v, value, direction, n_conditions in scored[:MAX_SUGGESTIONS]:
            _, new = run_what_if(engine, profile, {a: value}, base)
            pairs = status_changes(base, new)
            s = summarise(pairs)
            unit = PROFILE_FIELDS[a][1]
            value_text = format_quantity(value, unit) if unit else format_value(value)
            out[kind].append({
                "attribute": a, "attribute_label": attribute_label(a), "direction": direction,
                "value": value, "value_text": value_text, "current_value": profile.get(a),
                "current_value_text": _value_text(a, profile.get(a)),
                "is_fixed_attribute": fixed, "failing_conditions_targeted": n_conditions,
                "schemes_no_longer_failing": s["no_longer_failing"], "to_likely": s["to_likely"],
                "to_possibly": s["to_possibly"], "newly_failing": s["newly_failing"],
                "scheme_ids": [b.scheme_id for b, a_ in pairs
                               if b.status == NOT_ELIGIBLE and a_.status in LIKELY | {POSSIBLY}],
                "sentence": _sentence(a, value_text, direction, s["no_longer_failing"], s["to_likely"],
                                      s["to_possibly"]),
                "note": fixed_note() if fixed else None,
            })
    return {**out, "evaluated_count": len(base), "disclaimer": disclaimers.get("what_if")}
