"""Scheme metadata for result cards and group evidence for the explanation tree.

Loaded once at startup (read-only), next to the eligibility rulebook. Links come only from
`schemes.apply_url` / `schemes.official_info_url` (CLAUDE.md rule 11).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db import SCHEMA


@dataclass(frozen=True, slots=True)
class Category:
    value: str     # value_normalized, e.g. "education_learning"
    display: str   # e.g. "Education & Learning"


@dataclass(frozen=True, slots=True)
class SchemeMeta:
    scheme_id: str
    slug: str
    scheme_name: str
    state: str
    level: str
    categories: tuple[Category, ...]
    apply_url: str | None
    official_info_url: str | None
    application_text_mentions_date: bool
    benefit_types: tuple[str, ...] = ()   # distinct scheme_benefits.benefit_type, in benefit order


@dataclass(frozen=True, slots=True)
class GroupMeta:
    group_label: str | None
    original_source_text: str | None
    source_section_id: str | None


@dataclass(frozen=True, slots=True, eq=False)   # hashed by identity: usable as an lru_cache key
class Catalog:
    schemes: Mapping[str, SchemeMeta]
    groups: Mapping[str, GroupMeta]
    categories: tuple[Category, ...]   # every category value, most used first
    category_counts: Mapping[str, int]  # value_normalized -> number of schemes
    by_slug: Mapping[str, str]          # slug -> scheme_id

    def resolve(self, id_or_slug: str) -> str | None:
        """scheme_id for a scheme id or slug; None when neither exists."""
        if id_or_slug in self.schemes:
            return id_or_slug
        return self.by_slug.get(id_or_slug)


def _blank_to_none(v: str | None) -> str | None:
    return v if v not in ("", None) else None


def load_catalog(engine: Engine) -> Catalog:
    with engine.connect() as conn:
        cats: dict[str, list[Category]] = defaultdict(list)
        usage: dict[Category, set[str]] = defaultdict(set)
        for r in conn.execute(text(
            f"SELECT scheme_id, value_normalized, coalesce(value_display, value_original) AS display "
            f"FROM {SCHEMA}.scheme_categories WHERE mapping_type = 'category' ORDER BY scheme_id, mapping_id"
        )):
            c = Category(r.value_normalized, r.display)
            cats[r.scheme_id].append(c)
            usage[c].add(r.scheme_id)
        btypes: dict[str, list[str]] = defaultdict(list)
        for r in conn.execute(text(
            f"SELECT scheme_id, benefit_type FROM {SCHEMA}.scheme_benefits ORDER BY scheme_id, benefit_order"
        )):
            if r.benefit_type and r.benefit_type not in btypes[r.scheme_id]:
                btypes[r.scheme_id].append(r.benefit_type)
        schemes = {
            r.scheme_id: SchemeMeta(
                scheme_id=r.scheme_id, slug=r.slug, scheme_name=r.scheme_name, state=r.state, level=r.level,
                categories=tuple(cats.get(r.scheme_id, ())),
                apply_url=_blank_to_none(r.apply_url),
                official_info_url=_blank_to_none(r.official_info_url),
                application_text_mentions_date=bool(r.application_text_mentions_date),
                benefit_types=tuple(btypes.get(r.scheme_id, ())),
            )
            for r in conn.execute(text(
                f"SELECT scheme_id, slug, scheme_name, state, level, apply_url, official_info_url, "
                f"application_text_mentions_date FROM {SCHEMA}.schemes ORDER BY scheme_id"
            ))
        }
        groups = {
            r.group_id: GroupMeta(_blank_to_none(r.group_label), _blank_to_none(r.original_source_text),
                                  _blank_to_none(r.source_section_id))
            for r in conn.execute(text(
                f"SELECT group_id, group_label, original_source_text, source_section_id "
                f"FROM {SCHEMA}.scheme_condition_groups"
            ))
        }
    ordered = tuple(sorted(usage, key=lambda c: (-len(usage[c]), c.display)))
    counts = {c.value: len(usage[c]) for c in ordered}
    by_slug = {m.slug: m.scheme_id for m in schemes.values()}
    return Catalog(MappingProxyType(schemes), MappingProxyType(groups), ordered,
                   MappingProxyType(counts), MappingProxyType(by_slug))
