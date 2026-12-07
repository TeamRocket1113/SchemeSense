"""Life-event entry points (CLAUDE.md rule 18, feature E4).

A declarative registry. An event only proposes profile values and result filters; it never
changes a rule and never evaluates anything. The proposal is returned to the user, who sees and
can edit every pre-filled field before any evaluation (`apply` below returns a proposal only).

Each event:
- `prefill`: attribute -> value, set on the profile (replaces the current value; shown as a change).
- `add_to_lists`: list attribute -> values added to the current list (e.g. "farmer" is added to
  existing occupations rather than replacing them).
- `prompts`: attributes to ask next, in order (already answered ones are left out by `apply`).
- `filters`: category values (scheme_categories.category_value) and level for the results page.

Values use the vocabulary of DATA_DICTIONARY.md; tests validate every value against Profile and
every category against the database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from app.eligibility.models import Profile
from app.vocab import LIST_ATTRIBUTES


@dataclass(frozen=True, slots=True)
class LifeEvent:
    id: str
    title: str
    icon: str
    description: str
    prefill: MappingProxyType[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    add_to_lists: MappingProxyType[str, tuple[str, ...]] = field(default_factory=lambda: MappingProxyType({}))
    prompts: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    level: str | None = None


def _ev(id: str, title: str, icon: str, description: str, *, prefill: dict[str, Any] | None = None,
        add_to_lists: dict[str, tuple[str, ...]] | None = None, prompts: tuple[str, ...] = (),
        categories: tuple[str, ...] = (), level: str | None = None) -> LifeEvent:
    return LifeEvent(id, title, icon, description, MappingProxyType(dict(prefill or {})),
                     MappingProxyType(dict(add_to_lists or {})), prompts, categories, level)


LIFE_EVENTS: tuple[LifeEvent, ...] = (
    _ev("starting_college", "Starting college", "graduation-cap",
        "Scholarships, fee support and student schemes for an undergraduate course.",
        prefill={"student_status": True, "current_course_level": "undergraduate"},
        prompts=("age", "education_level", "institution_type", "marks_percentage", "annual_family_income",
                 "social_category"),
        categories=("education_learning",)),
    _ev("expecting_baby", "Expecting a baby", "baby",
        "Maternity benefits, nutrition and child health schemes.",
        prefill={"pregnant_or_lactating": True},
        prompts=("gender", "age", "annual_family_income", "bpl_status", "social_category"),
        categories=("health_wellness", "women_and_child")),
    _ev("starting_business", "Starting a business", "briefcase",
        "Loans, subsidies and support for a new enterprise. Results are for the business as the applicant.",
        prefill={"applicant_type": "business"},
        prompts=("registration_status",),
        categories=("business_entrepreneurship",)),
    _ev("farming", "Farming", "sprout",
        "Support for farmers: income support, inputs, insurance and equipment.",
        add_to_lists={"occupation": ("farmer",)},
        prompts=("owns_agricultural_land", "land_holding_area", "farmer_category", "annual_family_income"),
        categories=("agriculture_rural_environment",)),
    _ev("turning_60", "Turning 60 / senior citizen", "user-round",
        "Pensions and welfare schemes for senior citizens.",
        prefill={"senior_citizen": True},
        prompts=("age", "receives_pension", "annual_family_income", "bpl_status"),
        categories=("social_welfare_empowerment",)),
    _ev("lost_parent", "Lost a parent or guardian", "heart-handshake",
        "Support for children and young people who have lost a parent or guardian.",
        prompts=("orphan_status", "age", "student_status", "annual_family_income"),
        categories=("social_welfare_empowerment", "women_and_child")),
    _ev("got_married", "Got married", "rings",
        "Marriage assistance and schemes for married couples.",
        prefill={"marital_status": "married"},
        prompts=("gender", "age", "annual_family_income", "social_category"),
        categories=("social_welfare_empowerment", "women_and_child")),
    _ev("person_with_disability", "Person with disability", "accessibility",
        "Pensions, aids, scholarships and support for persons with disabilities.",
        prefill={"disability": True},
        prompts=("disability_percentage", "age", "annual_family_income"),
        categories=("social_welfare_empowerment",)),
    _ev("lost_job", "Lost job", "briefcase-business",
        "Unemployment allowance, skilling and job-search support.",
        prefill={"employment_status": ["unemployed"]},
        prompts=("age", "education_level", "registration_status", "annual_family_income"),
        categories=("skills_employment",)),
)

BY_ID: MappingProxyType[str, LifeEvent] = MappingProxyType({e.id: e for e in LIFE_EVENTS})


def describe(e: LifeEvent) -> dict[str, Any]:
    """The event for display, with title and description in the request's language."""
    from app.i18n.catalog import t
    return {"id": e.id, "title": t(f"event.{e.id}.title"), "icon": e.icon,
            "description": t(f"event.{e.id}.description"),
            "prefill": dict(e.prefill), "add_to_lists": {k: list(v) for k, v in e.add_to_lists.items()},
            "prompts": list(e.prompts), "filters": {"categories": list(e.categories), "level": e.level}}


def apply(e: LifeEvent, profile: Profile) -> tuple[Profile, list[dict[str, Any]], list[str]]:
    """Propose a profile: (proposed_profile, changed_fields, prompts still unanswered). No evaluation."""
    current = profile.model_dump(exclude_none=True)
    proposed = dict(current)
    for attr, value in e.prefill.items():
        proposed[attr] = list(value) if attr in LIST_ATTRIBUTES else value
    for attr, values in e.add_to_lists.items():
        existing = list(proposed.get(attr) or [])
        proposed[attr] = existing + [v for v in values if v not in existing]
    new = Profile.model_validate(proposed)
    new_values = new.model_dump()
    old_values = profile.model_dump()
    changed = [{"attribute": a, "from": old_values[a], "to": new_values[a]}
               for a in (*e.prefill, *e.add_to_lists) if old_values[a] != new_values[a]]
    prompts = [a for a in e.prompts if new_values[a] is None]
    return new, changed, prompts
