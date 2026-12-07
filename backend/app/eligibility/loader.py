"""Load condition trees from Postgres once, into immutable in-memory structures.

Ordering: rows are ordered by id. Within every scheme and every parent group the ids are
zero-padded in extraction order, so this reproduces the CSV order the reference engine uses
(and therefore its trace order).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db import SCHEMA

PAN_INDIA = "Pan India"


def freeze(value: Any) -> Any:
    """JSON value -> immutable equivalent (lists become tuples)."""
    if isinstance(value, list):
        return tuple(freeze(v) for v in value)
    if isinstance(value, dict):
        return MappingProxyType({k: freeze(v) for k, v in value.items()})
    return value


def thaw(value: Any) -> Any:
    """Inverse of freeze: a fresh mutable JSON value, so engine semantics see the original types."""
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    if isinstance(value, MappingProxyType):
        return {k: thaw(v) for k, v in value.items()}
    return value


@dataclass(frozen=True, slots=True)
class Condition:
    condition_id: str
    scheme_id: str
    group_id: str
    attribute: str
    operator: str
    value: Any                 # parsed comparison_value, frozen (thaw before use)
    value_is_container: bool   # True when value needs thawing
    value_type: str
    unit: str | None
    evaluation_mode: str
    is_mandatory: bool
    is_exclusion: bool
    original_source_sentence: str
    source_section_id: str | None
    extraction_confidence: float
    verification_status: str
    is_ordinal: bool           # reference: value_type == 'ordinal' or (education_level and str requirement)
    # Static ConditionResult fields, precomputed once. Private: only ever copied, never handed out.
    result_template: Mapping[str, Any] = field(default_factory=dict, compare=False, repr=False)

    def requirement(self) -> Any:
        return thaw(self.value) if self.value_is_container else self.value


@dataclass(frozen=True, slots=True)
class Group:
    group_id: str
    scheme_id: str
    parent_group_id: str | None
    logical_operator: str      # AND | OR
    group_role: str
    applicant_groups: frozenset[str]
    is_mandatory: bool
    conditions: tuple[Condition, ...]
    children: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Scheme:
    scheme_id: str
    scheme_name: str
    state: str
    verification_status: str
    evaluate_for_individual_profile: bool
    roots: tuple[str, ...]     # root group ids in order


@dataclass(frozen=True, slots=True)
class RuleBook:
    schemes: Mapping[str, Scheme]
    groups: Mapping[str, Group]
    scheme_order: tuple[str, ...]
    schemes_by_state: Mapping[str, tuple[str, ...]]   # state -> own schemes + Pan India, in scheme order

    def ids_for_state(self, state: str) -> tuple[str, ...]:
        if state in self.schemes_by_state:
            return self.schemes_by_state[state]
        return self.schemes_by_state.get(PAN_INDIA, ())

    @property
    def condition_count(self) -> int:
        return sum(len(g.conditions) for g in self.groups.values())


def _as_bool(v: Any) -> bool:
    return v if isinstance(v, bool) else str(v).lower() == "true"


def _none_if_empty(v: Any) -> Any:
    return None if v in ("", None) else v


def _with_template(c: Condition) -> Condition:
    tmpl = {
        "condition_id": c.condition_id, "group_id": c.group_id, "attribute": c.attribute,
        "operator": c.operator, "requirement": None, "unit": c.unit, "user_value": None,
        "result": None, "note": None, "is_mandatory": c.is_mandatory, "is_exclusion": c.is_exclusion,
        "evaluation_mode": c.evaluation_mode, "original_source_sentence": c.original_source_sentence,
        "source_section_id": c.source_section_id, "extraction_confidence": c.extraction_confidence,
        "verification_status": c.verification_status,
    }
    object.__setattr__(c, "result_template", tmpl)
    return c


def build_rulebook(schemes: Iterable[Mapping[str, Any]], groups: Iterable[Mapping[str, Any]],
                   conditions: Iterable[Mapping[str, Any]]) -> RuleBook:
    """Pure builder (used by the DB loader and by unit tests with synthetic rows).

    `comparison_value` must be parsed JSON (as psycopg returns jsonb), never JSON text.
    Input order is preserved within each group, parent and scheme.
    """
    conds_by_group: dict[str, list[Condition]] = defaultdict(list)
    for r in conditions:
        raw = r["comparison_value"]  # already-parsed JSON (jsonb); None for most self-declarations
        attribute = r["attribute"]
        conds_by_group[r["logical_group_id"]].append(_with_template(Condition(
            condition_id=r["condition_id"],
            scheme_id=r["scheme_id"],
            group_id=r["logical_group_id"],
            attribute=attribute,
            operator=r["operator"],
            value=freeze(raw),
            value_is_container=isinstance(raw, (list, dict)),
            value_type=r["value_type"],
            unit=_none_if_empty(r["unit"]),
            evaluation_mode=r["evaluation_mode"],
            is_mandatory=_as_bool(r["is_mandatory"]),
            is_exclusion=_as_bool(r["is_exclusion"]),
            original_source_sentence=r["original_source_sentence"],
            source_section_id=_none_if_empty(r["source_section_id"]),
            extraction_confidence=float(r["extraction_confidence"] or 0),
            verification_status=r["verification_status"],
            is_ordinal=r["value_type"] == "ordinal" or (attribute == "education_level" and isinstance(raw, str)),
        )))

    group_rows = list(groups)
    children: dict[str, list[str]] = defaultdict(list)
    roots: dict[str, list[str]] = defaultdict(list)
    for r in group_rows:
        parent = _none_if_empty(r["parent_group_id"])
        if parent:
            children[parent].append(r["group_id"])
        else:
            roots[r["scheme_id"]].append(r["group_id"])

    group_map = {
        r["group_id"]: Group(
            group_id=r["group_id"],
            scheme_id=r["scheme_id"],
            parent_group_id=_none_if_empty(r["parent_group_id"]),
            logical_operator=r["logical_operator"],
            group_role=r["group_role"],
            applicant_groups=frozenset(r["applicant_group"].split("|")),
            is_mandatory=_as_bool(r["is_mandatory"]),
            conditions=tuple(conds_by_group.get(r["group_id"], ())),
            children=tuple(children.get(r["group_id"], ())),
        )
        for r in group_rows
    }

    scheme_map: dict[str, Scheme] = {}
    for r in schemes:
        sid = r["scheme_id"]
        scheme_map[sid] = Scheme(
            scheme_id=sid,
            scheme_name=r["scheme_name"],
            state=r["state"],
            verification_status=r["verification_status"],
            evaluate_for_individual_profile=_as_bool(r["evaluate_for_individual_profile"]),
            roots=tuple(roots.get(sid, ())),
        )
    order = tuple(scheme_map)

    by_state: dict[str, list[str]] = defaultdict(list)
    states = {s.state for s in scheme_map.values()} | {PAN_INDIA}
    for sid in order:
        st = scheme_map[sid].state
        for target in states:
            if st == PAN_INDIA or st == target:
                by_state[target].append(sid)

    return RuleBook(
        schemes=MappingProxyType(scheme_map),
        groups=MappingProxyType(group_map),
        scheme_order=order,
        schemes_by_state=MappingProxyType({k: tuple(v) for k, v in by_state.items()}),
    )


_SCHEMES_SQL = f"""
SELECT scheme_id, scheme_name, state, verification_status::text AS verification_status,
       evaluate_for_individual_profile
FROM {SCHEMA}.schemes ORDER BY scheme_id"""

_GROUPS_SQL = f"""
SELECT group_id, scheme_id, parent_group_id, logical_operator, group_role, applicant_group, is_mandatory
FROM {SCHEMA}.scheme_condition_groups ORDER BY scheme_id, group_id"""

_CONDITIONS_SQL = f"""
SELECT condition_id, scheme_id, logical_group_id, attribute, operator, comparison_value, value_type, unit,
       evaluation_mode, is_mandatory, is_exclusion, original_source_sentence, source_section_id,
       extraction_confidence, verification_status::text AS verification_status
FROM {SCHEMA}.scheme_conditions ORDER BY scheme_id, condition_id"""


def load_rulebook(engine: Engine) -> RuleBook:
    """Read schemes, groups and conditions from Postgres (one round trip each)."""
    with engine.connect() as conn:
        schemes = [dict(r._mapping) for r in conn.execute(text(_SCHEMES_SQL))]
        groups = [dict(r._mapping) for r in conn.execute(text(_GROUPS_SQL))]
        conditions = [dict(r._mapping) for r in conn.execute(text(_CONDITIONS_SQL))]
    return build_rulebook(schemes, groups, conditions)
