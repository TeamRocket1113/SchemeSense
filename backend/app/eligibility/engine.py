"""Deterministic three-valued eligibility engine (port of SchemeSense_app_data/reference/engine.py).

Semantics are the reference's, checked by tests/parity. One documented difference in code
path, none in outcome: a child group with is_mandatory = false is excluded from its parent's
decision (CLAUDE.md rule 1). The reference compares a string there, so it always includes the
group; on the shipped data every such group has no mandatory member (always PASS) under an AND
parent, so results are identical. tests/parity/test_reference_quirk.py guards that invariant.

No LLM is involved in any decision.
"""

from __future__ import annotations

import operator as _op
from collections.abc import Iterable, Mapping
from typing import Any

from app.eligibility.loader import Condition, RuleBook
from app.eligibility.logic import FAIL, PASS, UNKNOWN, tri_and, tri_or
from app.eligibility.models import ConditionResult, EligibilityStatus, Profile, SchemeResult, Tri
from app.vocab import EDU_RANK, UNIT_TO_HECTARE

_COMPARE = {
    "greater_than": _op.gt,
    "greater_than_or_equal": _op.ge,
    "less_than": _op.lt,
    "less_than_or_equal": _op.le,
    "equals": _op.eq,
    "not_equals": _op.ne,
}

ProfileLike = Profile | Mapping[str, Any]

_set_attr = object.__setattr__


def fast_construct(cls, values: dict[str, Any]):
    """Build a pydantic model from trusted, complete engine values without validation.

    Equivalent to cls.model_construct(**values) when every field is supplied, but ~5x cheaper:
    model_construct dominated evaluate_all. tests/unit/test_engine_models.py checks equality with
    model_validate so a pydantic upgrade cannot silently break it.
    """
    m = cls.__new__(cls)
    _set_attr(m, "__dict__", values)
    _set_attr(m, "__pydantic_fields_set__", set(values))
    _set_attr(m, "__pydantic_extra__", None)
    _set_attr(m, "__pydantic_private__", None)
    return m


def _cmp(op: str, v: Any, r: Any) -> Tri:
    # KeyError for an unexpected operator propagates, as in the reference.
    return PASS if _COMPARE[op](v, r) else FAIL


def evaluate_condition(c: Condition, p: Mapping[str, Any]) -> tuple[Tri, Any, str | None]:
    """Return (result, user_value, note) for one condition. Mirrors Engine.eval_condition."""
    if c.evaluation_mode == "self_declaration":
        v = p.get("declarations", {}).get(c.condition_id)
        if v is None:
            return UNKNOWN, None, "self-declaration not answered"
        return (PASS if v else FAIL), v, "self-declared"

    a, op = c.attribute, c.operator
    if a not in p or p[a] is None:
        return UNKNOWN, None, f"profile has no value for '{a}'"
    v = p[a]
    req = c.requirement()
    try:
        if c.is_ordinal:
            if v not in EDU_RANK or req not in EDU_RANK:
                return UNKNOWN, v, "ordinal value not on scale"
            return _cmp(op, EDU_RANK[v], EDU_RANK[req]), v, "ordinal comparison"
        if a == "land_holding_area":
            unit = c.unit or "hectare"
            if unit not in UNIT_TO_HECTARE:
                return UNKNOWN, v, f"unit '{unit}' has no fixed conversion"
            req = req * UNIT_TO_HECTARE[unit]
        if op in ("in", "not_in"):
            reqset = set(req if isinstance(req, list) else [req])
            vals = set(v) if isinstance(v, (list, tuple, set)) else {v}
            hit = bool(vals & reqset)
            return ((PASS if hit else FAIL) if op == "in" else (FAIL if hit else PASS)), v, None
        if op in ("equals", "not_equals"):
            eq = (v == req) if not isinstance(v, list) else (req in v)
            return ((PASS if eq else FAIL) if op == "equals" else (FAIL if eq else PASS)), v, None
        if op == "between":
            return (PASS if req[0] <= float(v) <= req[1] else FAIL), v, None
        if op in ("exists", "not_exists"):
            has = bool(v)
            return ((PASS if has else FAIL) if op == "exists" else (FAIL if has else PASS)), v, None
        return _cmp(op, float(v), float(req)), v, None
    except (TypeError, ValueError) as e:
        return UNKNOWN, v, f"type mismatch: {e}"


class EligibilityEngine:
    """Evaluates profiles against an immutable RuleBook. Thread-safe (no mutable state)."""

    def __init__(self, rulebook: RuleBook):
        self.rb = rulebook

    # ------------------------------------------------------------------ group / scheme
    def _eval_group(self, gid: str, p: Mapping[str, Any], trace: list[ConditionResult],
                    group_results: dict[str, Tri] | None = None) -> Tri:
        g = self.rb.groups[gid]
        results: list[Tri] = []
        for c in g.conditions:
            res, val, why = evaluate_condition(c, p)
            d = c.result_template.copy()   # static fields; group_id == c.group_id
            d["requirement"] = c.requirement()
            d["user_value"] = val
            d["result"] = res
            d["note"] = why
            trace.append(fast_construct(ConditionResult, d))
            if c.is_mandatory:
                results.append(res)
        for ch in g.children:
            r = self._eval_group(ch, p, trace, group_results)
            if self.rb.groups[ch].is_mandatory:   # non-mandatory members are displayed, not decisive
                results.append(r)
        out = tri_or(results) if g.logical_operator == "OR" else tri_and(results)
        if group_results is not None:   # explain view only; never affects the decision
            group_results[gid] = out
        return out

    def applicable_roots(self, scheme_id: str, applicant_type: str) -> list[str]:
        out = []
        for gid in self.rb.schemes[scheme_id].roots:
            grp = self.rb.groups[gid].applicant_groups
            if applicant_type in grp or ("unspecified" in grp and applicant_type == "individual"):
                out.append(gid)
        return out

    def evaluate(self, scheme_id: str, profile: ProfileLike,
                 group_results: dict[str, Tri] | None = None) -> SchemeResult:
        """Evaluate one scheme. If `group_results` is given, it is filled with every evaluated
        group's own result (for the explanation tree); the decision is identical either way."""
        p = _as_dict(profile)
        s = self.rb.schemes[scheme_id]
        atype = p.get("applicant_type", "individual")
        if atype == "individual" and not s.evaluate_for_individual_profile and not p.get("include_non_individual"):
            return self._not_applicable(s, "scheme targets non-individual applicants")
        roots = self.applicable_roots(scheme_id, atype)
        if not roots:
            return self._not_applicable(s, f"no eligibility rules for applicant type '{atype}'")

        trace: list[ConditionResult] = []
        res = tri_and([self._eval_group(g, p, trace, group_results) for g in roots])
        has_mandatory = any(t.is_mandatory for t in trace)
        if not has_mandatory:
            res = UNKNOWN  # guard: no mandatory rule extracted -> never claim eligibility

        if res == PASS:
            status = (EligibilityStatus.ELIGIBLE if s.verification_status == "VERIFIED"
                      else EligibilityStatus.LIKELY_ELIGIBLE_VERIFICATION_REQUIRED)
        elif res == FAIL:
            status = EligibilityStatus.NOT_ELIGIBLE
        else:
            status = EligibilityStatus.POSSIBLY_ELIGIBLE
        if not trace:
            status = EligibilityStatus.POSSIBLY_ELIGIBLE

        return fast_construct(SchemeResult, {
            "scheme_id": scheme_id, "scheme_name": s.scheme_name, "status": status, "reason": None,
            "logic_result": res, "no_rules_extracted": not has_mandatory,
            "verification_status": s.verification_status,
            "failed": tuple([t for t in trace if t.result == FAIL and t.is_mandatory]),
            "unknown": tuple([t for t in trace if t.result == UNKNOWN and t.is_mandatory]),
            "trace": tuple(trace),
        })

    def evaluate_all(self, profile: ProfileLike, scheme_ids: Iterable[str] | None = None,
                     restrict_to_state: bool = True) -> dict[str, SchemeResult]:
        """Evaluate every scheme (or `scheme_ids`). With a state in the profile, only that state's
        schemes plus Pan India are evaluated (reference default restrict_to_state=True)."""
        p = _as_dict(profile)
        if "state" in p and restrict_to_state:
            if scheme_ids is None:
                ids: Iterable[str] = self.rb.ids_for_state(p["state"])
            else:
                allowed = ("Pan India", p["state"])
                ids = [i for i in scheme_ids if self.rb.schemes[i].state in allowed]
        else:
            ids = self.rb.scheme_order if scheme_ids is None else list(scheme_ids)
        return {i: self.evaluate(i, p) for i in ids}

    @staticmethod
    def _not_applicable(s, reason: str) -> SchemeResult:
        return fast_construct(SchemeResult, {
            "scheme_id": s.scheme_id, "scheme_name": s.scheme_name,
            "status": EligibilityStatus.NOT_APPLICABLE, "reason": reason, "logic_result": None,
            "no_rules_extracted": None, "verification_status": s.verification_status,
            "failed": (), "unknown": (), "trace": (),
        })


def _as_dict(profile: ProfileLike) -> Mapping[str, Any]:
    return profile.to_engine_dict() if isinstance(profile, Profile) else profile
