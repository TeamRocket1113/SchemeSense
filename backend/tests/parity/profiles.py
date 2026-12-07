"""Seeded random profiles from the data-dictionary vocabulary, biased towards rule boundaries.

Numeric values are drawn from the thresholds actually used in scheme_conditions (exact, +-1,
+-0.5) so equality boundaries are exercised; declarations answer a random subset of the
self-declaration conditions of schemes the profile will be evaluated against.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any, Literal, get_args, get_origin

from app.eligibility import Profile, RuleBook
from app.vocab import EDU_RANK, STATES, UNIT_TO_HECTARE

NUMERIC = {
    "age": (0, 100), "family_member_age": (0, 100), "annual_family_income": (0, 5_000_000),
    "annual_income": (0, 3_000_000), "monthly_family_income": (0, 200_000), "monthly_income": (0, 150_000),
    "marks_percentage": (0, 100), "cgpa": (0, 10), "disability_percentage": (0, 100),
    "residence_duration_years": (0, 60), "land_holding_area": (0, 20),
}
BOOLEANS = [
    "student_status", "disability", "bpl_status", "owns_agricultural_land", "minority_community",
    "government_employee", "receives_pension", "pregnant_or_lactating", "family_member_disability",
    "income_tax_payer", "orphan_status", "family_member_government_employee", "family_income_tax_payer",
    "senior_citizen",
]


def _literal_values(field: str) -> list[Any]:
    """Allowed values of a Literal (or list[Literal]) field on Profile."""
    out: list[Any] = []

    def walk(t: Any) -> None:
        if get_origin(t) is Literal:
            out.extend(get_args(t))
        else:
            for a in get_args(t):
                walk(a)

    walk(Profile.model_fields[field].annotation)
    return out


SCALAR_ENUMS = ["gender", "social_category", "citizenship", "rural_or_urban", "marital_status", "religion",
                "institution_type", "farmer_category"]
LISTS = ["occupation", "registration_status", "existing_benefits", "employment_status"]


class ProfileGenerator:
    def __init__(self, rb: RuleBook, seed: int):
        self.rnd = random.Random(seed)
        self.thresholds: dict[str, list[float]] = defaultdict(list)
        self.declarations_by_state: dict[str, list[str]] = defaultdict(list)
        for g in rb.groups.values():
            state = rb.schemes[g.scheme_id].state
            for c in g.conditions:
                if c.evaluation_mode == "self_declaration":
                    self.declarations_by_state[state].append(c.condition_id)
                    continue
                if c.attribute not in NUMERIC:
                    continue
                vals = c.requirement() if isinstance(c.requirement(), list) else [c.requirement()]
                for v in vals:
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        if c.attribute == "land_holding_area" and (c.unit or "hectare") in UNIT_TO_HECTARE:
                            v = v * UNIT_TO_HECTARE[c.unit or "hectare"]
                        self.thresholds[c.attribute].append(v)
        self.enum_values = {f: _literal_values(f) for f in SCALAR_ENUMS + LISTS}
        self.edu = list(EDU_RANK)

    def _number(self, attr: str) -> float:
        lo, hi = NUMERIC[attr]
        th = self.thresholds.get(attr)
        r = self.rnd.random()
        if th and r < 0.7:
            v = self.rnd.choice(th)
            return max(0, v + self.rnd.choice([0, 0, 0, -1, 1, -0.5, 0.5]))
        return round(self.rnd.uniform(lo, hi), self.rnd.choice([0, 0, 2]))

    def profile(self) -> dict[str, Any]:
        rnd = self.rnd
        density = rnd.choice([0.15, 0.4, 0.7, 0.95])   # sparse to near-complete profiles
        kw: dict[str, Any] = {}

        def maybe(attr, fn):
            if rnd.random() < density:
                kw[attr] = fn()

        if rnd.random() < 0.9:
            kw["state"] = rnd.choice(STATES)
        if rnd.random() < 0.7:
            kw["domicile"] = kw.get("state") if rnd.random() < 0.75 and "state" in kw else rnd.choice(STATES)
        for a in NUMERIC:
            maybe(a, lambda a=a: self._number(a))
        for a in BOOLEANS:
            maybe(a, lambda: rnd.random() < 0.5)
        for a in SCALAR_ENUMS:
            maybe(a, lambda a=a: rnd.choice(self.enum_values[a]))
        maybe("education_level", lambda: rnd.choice(self.edu))
        maybe("current_course_level", lambda: rnd.choice(self.edu))
        for a in LISTS:
            vals = self.enum_values[a]
            maybe(a, lambda vals=vals: [] if rnd.random() < 0.3 else rnd.sample(vals, rnd.randint(1, min(3, len(vals)))))

        r = rnd.random()
        if r < 0.06:
            kw["applicant_type"] = rnd.choice(["business", "organisation", "institution", "group", "government",
                                               "community"])
        elif r < 0.14:
            kw["include_non_individual"] = True

        pool = self.declarations_by_state.get(kw.get("state", ""), []) + self.declarations_by_state["Pan India"]
        if pool and rnd.random() < 0.6:
            chosen = rnd.sample(pool, min(len(pool), rnd.randint(1, 120)))
            kw["declarations"] = {cid: rnd.random() < 0.6 for cid in chosen}

        return Profile(**kw).to_engine_dict()

    def profiles(self, n: int) -> list[dict[str, Any]]:
        return [self.profile() for _ in range(n)]
