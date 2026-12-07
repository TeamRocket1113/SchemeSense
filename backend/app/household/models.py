"""Household profiles (CLAUDE.md rule 15, feature E1).

A household has shared attributes, entered once, and 1-8 members. Each member inherits the
shared attributes unless the member sets the same attribute (an override). `merge` is the only
place the two are combined: member value wins, a value missing from both stays missing (UNKNOWN).
Nothing is defaulted or derived, so every member is evaluated by the ordinary engine.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.eligibility.models import Profile, StateName
from app.vocab import RuralUrban, Religion, SocialCategory

MAX_MEMBERS = 8

# Attributes entered once for the whole household (rule 15). Order = form order.
SHARED_ATTRIBUTES: tuple[str, ...] = (
    "state", "domicile", "annual_family_income", "monthly_family_income", "bpl_status",
    "rural_or_urban", "minority_community", "religion", "social_category",
)

Relation = Literal["self", "spouse", "child", "parent", "grandparent", "grandchild", "sibling",
                   "parent_in_law", "child_in_law", "other_relative"]

MEMBER_KEYS = frozenset({"member_id", "label", "relation"})


class HouseholdShared(BaseModel):
    """Shared attributes. Same types as Profile, so the vocabulary cannot drift."""

    model_config = ConfigDict(extra="forbid")

    state: StateName | None = None
    domicile: StateName | None = None
    annual_family_income: float | None = None
    monthly_family_income: float | None = None
    bpl_status: bool | None = None
    rural_or_urban: RuralUrban | None = None
    minority_community: bool | None = None
    religion: Religion | None = None
    social_category: SocialCategory | None = None


class HouseholdMember(Profile):
    """One member: identification plus any Profile attribute (individual attributes, overrides of
    shared ones, and self-declaration answers in `declarations`)."""

    member_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    label: str = Field(min_length=1, max_length=40, description="display name chosen by the user, e.g. 'Me'")
    relation: Relation | None = None

    @field_validator("applicant_type")
    @classmethod
    def _individual(cls, v: str) -> str:
        if v != "individual":
            raise ValueError("household members are evaluated as individuals")
        return v

    def own_values(self) -> dict[str, Any]:
        """The member's own (non-missing) profile values, without the identification fields."""
        return {k: v for k, v in self.model_dump(exclude_none=True).items() if k not in MEMBER_KEYS}

    def overrides(self) -> list[str]:
        """Shared attributes this member sets itself."""
        own = self.own_values()
        return [a for a in SHARED_ATTRIBUTES if a in own]


class Household(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shared: HouseholdShared = Field(default_factory=HouseholdShared)
    members: list[HouseholdMember] = Field(min_length=1, max_length=MAX_MEMBERS)

    @model_validator(mode="after")
    def _unique_ids(self) -> Household:
        ids = [m.member_id for m in self.members]
        if len(ids) != len(set(ids)):
            raise ValueError("member_id values must be unique")
        return self


def merge(shared: HouseholdShared, member: HouseholdMember) -> Profile:
    """Member value overrides the shared value; a value missing from both stays missing."""
    values = shared.model_dump(exclude_none=True)
    values.update(member.own_values())
    return Profile.model_validate(values)
