"""Which profile attribute(s) a document is evidence for (CLAUDE.md rule 17).

This table is the only source of document -> attribute edges. It is written by hand, not inferred,
so every edge can be justified: the document is what an issuing authority would ask for to prove
that attribute. Keys are `documents_required.checklist_key` values; attributes are profile
attributes from DATA_DICTIONARY.md. Income variants stay separate attributes (rule 7): the
certificate evidences each of them, nothing is converted.
"""

from __future__ import annotations

from types import MappingProxyType

DOCUMENT_EVIDENCES: MappingProxyType[str, tuple[str, ...]] = MappingProxyType({
    "caste_certificate": ("social_category",),
    "income_certificate": ("annual_family_income", "annual_income", "monthly_family_income", "monthly_income"),
    "disability_certificate": ("disability", "disability_percentage"),
    "domicile_certificate": ("domicile", "state"),
    "birth_or_age_proof": ("age",),
    "educational_marksheet_or_certificate": ("education_level", "marks_percentage"),
    "admission_or_bonafide_certificate": ("student_status", "current_course_level"),
    "bpl_proof": ("bpl_status",),
    "ration_card": ("bpl_status",),
    "welfare_board_registration": ("registration_status",),
    "land_records": ("owns_agricultural_land", "land_holding_area"),
})


def evidenced_attributes(checklist_key: str) -> tuple[str, ...]:
    return DOCUMENT_EVIDENCES.get(checklist_key, ())
