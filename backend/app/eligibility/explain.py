"""Deterministic explanation formatter (CLAUDE.md rule 4).

Turns an evaluated condition into display text, e.g.
    "Annual family income must be at most ₹2,50,000 — you entered ₹3,20,000 → Fails"

Every number and value comes from the stored rule (`requirement`, `unit`) or the user's own
profile value (`user_value`); nothing is estimated or filled in. No LLM is used here.

Wording comes from the templates of the request's language (app.i18n.catalog, `?lang=`).
Numbers are formatted here (Indian digit grouping) and inserted into the chosen template, so a
figure never passes through translation. Source sentences are never translated.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.eligibility.models import ConditionResult, Tri
from app.i18n.catalog import t, t_opt
from app.vocab import ATTRIBUTE_LABELS, LIST_ATTRIBUTES, UNIT_LABELS, VALUE_LABELS

_SNAKE = re.compile(r"^[a-z0-9_]+$")


# ------------------------------------------------------------------------------------ numbers
def format_indian_number(x: float | int) -> str:
    """Indian digit grouping: 250000 -> "2,50,000", 12345678.5 -> "1,23,45,678.5".

    Whole numbers get no decimals. Fractions are never rounded (a stored 0.025 stays 0.025):
    the shortest decimal that round-trips to the same float is shown.
    """
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError(f"not a finite number: {x!r}")
    neg = x < 0
    x = abs(x)
    if float(x).is_integer():
        whole, frac = str(int(x)), ""
    else:
        s = repr(float(x))
        if "e" in s:  # tiny values: expand without scientific notation
            s = format(Decimal(s), "f")
        whole, _, frac = s.partition(".")
        frac = frac.rstrip("0")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + (f".{frac}" if frac else "")


def format_quantity(x: Any, unit: str | None) -> str:
    """A number with its stored unit: ₹ for INR, % for percent, "years", "hectares", ..."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return format_value(x)
    n = format_indian_number(x)
    if unit in ("INR", "percent", "points_out_of_10"):
        return t(f"qty.{unit}", n=n)
    if unit in UNIT_LABELS:
        return t(f"qty.{unit}.{'one' if x == 1 else 'many'}", n=n)
    return t("qty.other", n=n, unit=unit) if unit else n


# ------------------------------------------------------------------------------------- values
def attribute_label(attribute: str) -> str:
    return t_opt(f"attr.{attribute}", ATTRIBUTE_LABELS.get(attribute) or attribute.replace("_", " ").capitalize())


def format_value(v: Any) -> str:
    """One enum / boolean / text value. States and other proper names are shown as stored
    (or under the catalog's name for them in the selected language)."""
    if isinstance(v, bool):
        return t("value.true" if v else "value.false")
    if isinstance(v, (int, float)):
        return format_indian_number(v)
    s = str(v)
    if s in VALUE_LABELS:
        return t_opt(f"value.{s}", VALUE_LABELS[s])
    if _SNAKE.match(s):
        return t_opt(f"value.{s}", s.replace("_", " ").capitalize())
    return t_opt(f"value.{s}", t_opt(f"state.{s}", s))


def _join(values: Sequence[Any], last: str = "or") -> str:
    items = [format_value(v) for v in values]
    if len(items) <= 1:
        return "".join(items)
    return t(f"join.{last}", head=t("join.sep").join(items[:-1]), last=items[-1])


def _as_list(v: Any) -> list[Any]:
    return list(v) if isinstance(v, (list, tuple, set, frozenset)) else [v]


# -------------------------------------------------------------------------------- requirement
@dataclass(frozen=True)
class Requirement:
    text: str     # short form, e.g. "at most ₹4,50,000", "one of SC, ST or OBC"
    clause: str   # verb phrase after "must", e.g. "be at most ₹4,50,000", "not include another scholarship"


_CMP = {"less_than_or_equal": "req.at_most", "less_than": "req.less_than",
        "greater_than_or_equal": "req.at_least", "greater_than": "req.more_than"}


def _be(text: str) -> Requirement:
    return Requirement(text, t("clause.be", v=text))


def format_requirement(attribute: str, operator: str, requirement: Any, unit: str | None) -> Requirement:
    """Render a stored rule. The operator always states what must hold to PASS."""
    q = lambda v: format_quantity(v, unit)  # noqa: E731
    if operator in _CMP:
        return _be(t(_CMP[operator], v=q(requirement)))
    if operator == "between":
        lo, hi = _as_list(requirement)
        # Word units go once at the end ("between 18 and 40 years"); symbols stay on both (₹, %).
        lo_text = format_indian_number(lo) if unit in UNIT_LABELS and not isinstance(lo, bool) else q(lo)
        return _be(t("req.between", lo=lo_text, hi=q(hi)))
    if operator in ("equals", "not_equals"):
        if isinstance(requirement, bool):
            # boolean domain: "not Yes" is exactly "No"
            want = requirement if operator == "equals" else not requirement
            return _be(format_value(want))
        v = q(requirement) if isinstance(requirement, (int, float)) else format_value(requirement)
        if operator == "not_equals":
            return Requirement(t("req.not", v=v), t("clause.not_be", v=v))
        return _be(v)
    if operator in ("in", "not_in"):
        values = _as_list(requirement)
        many = len(values) > 1
        listed = _join(values)
        if attribute in LIST_ATTRIBUTES:
            v = t("req.any_of", list=listed) if many else listed
            if operator == "in":
                return Requirement(t("req.includes", v=v), t("clause.include", v=v))
            return Requirement(t("req.not_includes", v=v), t("clause.not_include", v=v))
        if operator == "in":
            return _be(t("req.one_of", list=listed) if many else listed)
        v = t("req.any_of", list=listed) if many else listed
        return Requirement(t("req.not", v=v), t("clause.not_be", v=v))
    if operator == "exists":
        return _be(t("req.provided"))
    if operator == "not_exists":
        return Requirement(t("req.not_provided"), t("clause.not_be", v=t("req.provided")))
    raise ValueError(f"unknown operator {operator!r}")


def format_user_value(attribute: str, value: Any, unit: str | None) -> str | None:
    """The user's own value as entered. None when the profile has no value."""
    if value is None:
        return None
    if attribute == "land_holding_area":
        unit = "hectare"  # profile land is always in hectares (the rule may be in acres)
    if isinstance(value, (list, tuple, set)):
        return _join(sorted(value, key=str), last="and") if value else t("value.none_list")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return format_quantity(value, unit)
    return format_value(value)


def unknown_reason(c: ConditionResult) -> str | None:
    """Plain wording of why a condition could not be decided (from the engine's note)."""
    if c.result != Tri.UNKNOWN:
        return None
    note = c.note or ""
    if c.evaluation_mode == "self_declaration":
        return t("reason.not_answered")
    if c.user_value is None:
        return t("reason.not_provided")
    if note == "ordinal value not on scale":
        return t("reason.not_on_scale")
    if note.startswith("unit "):
        return t("reason.unit", unit=c.unit)
    return t("reason.cannot_compare")


# --------------------------------------------------------------------------------------- view
def condition_view(c: ConditionResult) -> dict[str, Any]:
    """All ConditionResult fields plus the rendered display fields (attribute_label,
    requirement_text, user_value_text, result_label, reason_text, question_text, line)."""
    d = dict(c.__dict__)
    reason = unknown_reason(c)
    result = str(c.result)
    result_word = t(f"result.{result}")
    tail = (t("tail.with_reason", result=result_word, reason=reason) if reason and c.user_value is not None
            else result_word)

    if c.evaluation_mode == "self_declaration":
        question = c.original_source_sentence   # official English wording, never translated
        answered = format_value(bool(c.user_value)) if c.user_value is not None else None
        d.update(
            attribute_label=attribute_label(c.attribute),
            requirement_text=t("decl.requirement"),
            user_value_text=answered,
            question_text=question,
            line=(t("line.decl", question=question, answer=answered, result=result_word) if answered
                  else t("line.decl_missing", question=question, result=result_word)),
        )
    else:
        label = attribute_label(c.attribute)
        req = format_requirement(c.attribute, c.operator, c.requirement, c.unit)
        user = format_user_value(c.attribute, c.user_value, c.unit)
        kw = {"label": label, "clause": req.clause, "requirement": req.text}
        d.update(
            attribute_label=label,
            requirement_text=req.text,
            user_value_text=user,
            question_text=None,
            line=(t("line.attr", user=user, tail=tail, **kw) if user is not None
                  else t("line.attr_missing", result=result_word, **kw)),
        )
    d["result_label"] = t(f"result_label.{result}")
    d["reason_text"] = reason
    return d


# --------------------------------------------------------------------------------------- tree
_ROLES: frozenset[str] = frozenset({
    "conditional_scope", "conditional_scope_body", "labelled_scenarios", "scenario", "exclusion_list",
})


def group_label_text(role: str, operator: str) -> str:
    if role in _ROLES:
        return t(f"role.{role}")
    return t("group.any" if operator == "OR" else "group.all")

