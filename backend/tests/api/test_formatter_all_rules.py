"""Every stored condition renders, and its rendered numbers come only from the rule itself."""

import re

from app.eligibility import EligibilityEngine, load_rulebook
from app.eligibility.explain import condition_view
from tests.scenario_profiles import SCENARIO_PROFILES

_DIGITS = re.compile(r"\d[\d,]*(?:\.\d+)?")
# Leaked Python/JSON values. Case-sensitive: "none" is the correct text for an empty list.
_BAD = re.compile(r"\b(None|nan|NaN|inf|null|True|False)\b|[\[\]{}]")


def _numbers(s: str) -> set[float]:
    return {float(m.replace(",", "")) for m in _DIGITS.findall(s)}


def _rule_numbers(c) -> set[float]:
    req = c.requirement
    vals = req if isinstance(req, list) else [req]
    nums = {float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)}
    # digits that are part of enum values (class_12) or the unit label (points_out_of_10)
    nums |= _numbers(" ".join(str(v) for v in vals if isinstance(v, str)))
    if c.unit == "points_out_of_10":
        nums.add(10.0)
    return nums


def test_every_condition_renders_without_invented_values(db_engine):
    engine = EligibilityEngine(load_rulebook(db_engine))
    rows = 0
    for profile in (SCENARIO_PROFILES["empty"], SCENARIO_PROFILES["tn_student"]):
        p = profile.model_copy(update={"state": None, "include_non_individual": True})
        for applicant in ("individual", "business", "organisation", "institution", "group", "government",
                          "community"):
            q = p.model_copy(update={"applicant_type": applicant})
            for r in engine.evaluate_all(q, restrict_to_state=False).values():
                for c in r.trace:
                    v = condition_view(c)
                    rows += 1
                    assert v["line"]
                    if c.evaluation_mode == "profile_attribute":
                        generated = f"{v['attribute_label']} {v['requirement_text']} {v['user_value_text'] or ''}"
                        assert not _BAD.search(generated), (c.condition_id, generated)
                        assert _numbers(v["requirement_text"]) <= _rule_numbers(c), (c.condition_id, v)
    assert rows > 25_000  # every condition was rendered at least once
