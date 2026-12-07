"""How to ask for one structured profile attribute: label, question, input type, unit, allowed values.

Allowed values are read from the Literal types on Profile (the API's own validation), so a
question can never offer a value the API would reject.
"""

from __future__ import annotations

from functools import cache
from typing import Any, Literal, get_args, get_origin

from app.eligibility.explain import attribute_label, format_value
from app.eligibility.models import Profile
from app.i18n.catalog import t_opt
from app.vocab import FIXED_ATTRIBUTES, INPUT_COST, LIST_ATTRIBUTES, PROFILE_FIELDS

SENSITIVE_ATTRIBUTES = frozenset({
    "annual_family_income", "annual_income", "monthly_family_income", "monthly_income",
    "social_category", "disability", "disability_percentage", "religion", "minority_community",
})


def is_structured(attribute: str) -> bool:
    """A profile attribute the form can ask for (not a self-declaration topic)."""
    return attribute in PROFILE_FIELDS


@cache
def allowed_values(attribute: str) -> tuple[Any, ...]:
    out: list[Any] = []

    def walk(t: Any) -> None:
        if get_origin(t) is Literal:
            out.extend(get_args(t))
        else:
            for a in get_args(t):
                walk(a)

    walk(Profile.model_fields[attribute].annotation)
    return tuple(out)


def input_cost(attribute: str) -> int:
    return INPUT_COST[PROFILE_FIELDS[attribute][0]]


def question(attribute: str) -> dict[str, Any]:
    input_type, unit, text = PROFILE_FIELDS[attribute]
    values = allowed_values(attribute) if input_type in ("enum", "enum_list") else ()
    return {
        "attribute": attribute,
        "label": attribute_label(attribute),
        "question_text": t_opt(f"question.{attribute}", text),
        "input_type": input_type,
        "unit": unit,
        "is_list": attribute in LIST_ATTRIBUTES,
        "allowed_values": [{"value": v, "label": format_value(v)} for v in values],
        "is_fixed": attribute in FIXED_ATTRIBUTES,
        "is_sensitive": attribute in SENSITIVE_ATTRIBUTES,
    }
