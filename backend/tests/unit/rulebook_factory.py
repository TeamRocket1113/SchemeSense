"""Build small synthetic rulebooks for unit tests (no database needed)."""

from typing import Any

from app.eligibility.loader import Condition, RuleBook, build_rulebook


def cond(cid: str, attribute: str, operator: str, value: Any, *, group: str = "S1-g001", scheme: str = "S1",
         value_type: str = "enum", unit: str | None = None, mode: str = "profile_attribute",
         mandatory: bool = True, exclusion: bool = False) -> dict[str, Any]:
    return dict(
        condition_id=cid, scheme_id=scheme, logical_group_id=group, attribute=attribute, operator=operator,
        comparison_value=value, value_type=value_type, unit=unit, evaluation_mode=mode,
        is_mandatory=mandatory, is_exclusion=exclusion, original_source_sentence=f"source sentence for {cid}",
        source_section_id=f"{scheme}-elig-01", extraction_confidence=0.85, verification_status="UNVERIFIED",
    )


def group(gid: str, *, scheme: str = "S1", parent: str | None = None, op: str = "AND",
          applicant_group: str = "individual", mandatory: bool = True, role: str = "root") -> dict[str, Any]:
    return dict(group_id=gid, scheme_id=scheme, parent_group_id=parent, logical_operator=op, group_role=role,
                applicant_group=applicant_group, is_mandatory=mandatory)


def scheme(sid: str = "S1", *, state: str = "Pan India", verification: str = "UNVERIFIED",
           individual: bool = True, name: str | None = None) -> dict[str, Any]:
    return dict(scheme_id=sid, scheme_name=name or f"Scheme {sid}", state=state,
                verification_status=verification, evaluate_for_individual_profile=individual)


def rulebook(schemes: list[dict], groups: list[dict], conditions: list[dict]) -> RuleBook:
    return build_rulebook(schemes, groups, conditions)


def one_condition(attribute: str, operator: str, value: Any, **kw: Any) -> Condition:
    """A single compiled Condition, for operator-level tests."""
    rb = rulebook([scheme()], [group("S1-g001")], [cond("S1-c001", attribute, operator, value, **kw)])
    return rb.groups["S1-g001"].conditions[0]
