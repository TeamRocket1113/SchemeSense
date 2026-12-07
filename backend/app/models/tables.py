"""SQLAlchemy models mirroring SchemeSense_app_data/schema.sql column for column.

The DDL itself is owned by schema.sql (applied by Alembic revision 0001). These models are
never used to create tables; tests/db/test_model_parity.py checks them against the live DB.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.config import get_settings
from app.models.base import Base, VerificationLevel

_SCHEMES_FK = "schemesense.schemes.scheme_id"
_SECTIONS_FK = "schemesense.scheme_sections.section_id"
_GROUPS_FK = "schemesense.scheme_condition_groups.group_id"


def _scheme_fk(nullable: bool = False) -> Any:
    return mapped_column(String(24), ForeignKey(_SCHEMES_FK, ondelete="CASCADE"), nullable=nullable)


# ------------------------------------------------------------------ schemes
class Scheme(Base):
    __tablename__ = "schemes"
    __table_args__ = (
        CheckConstraint("state_type IN ('national','state','union_territory')"),
        CheckConstraint("level IN ('Central','State/UT')"),
        CheckConstraint("eligibility_complexity IN ('simple','moderate','complex')"),
    )

    scheme_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    scheme_name: Mapped[str] = mapped_column(Text, nullable=False)
    scheme_name_original: Mapped[str | None] = mapped_column(Text)
    short_title: Mapped[str | None] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    state_type: Mapped[str] = mapped_column(Text, nullable=False)
    department: Mapped[str | None] = mapped_column(Text)
    level: Mapped[str] = mapped_column(Text, nullable=False)
    level_original: Mapped[str | None] = mapped_column(Text)
    categories: Mapped[str | None] = mapped_column(Text)
    subcategories: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[str | None] = mapped_column(Text)
    target_beneficiaries: Mapped[str | None] = mapped_column(Text)
    target_beneficiaries_status: Mapped[str] = mapped_column(Text, nullable=False)
    applicant_classes: Mapped[str | None] = mapped_column(Text)
    evaluate_for_individual_profile: Mapped[bool] = mapped_column(Boolean, nullable=False)
    brief_description: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    apply_url: Mapped[str | None] = mapped_column(Text)
    apply_url_type: Mapped[str | None] = mapped_column(Text)
    apply_source_id: Mapped[str | None] = mapped_column(Text)
    official_info_url: Mapped[str | None] = mapped_column(Text)
    official_info_source_id: Mapped[str | None] = mapped_column(Text)
    guidelines_url: Mapped[str | None] = mapped_column(Text)
    has_official_source: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_count: Mapped[int] = mapped_column(Integer, nullable=False)
    application_modes: Mapped[str | None] = mapped_column(Text)
    submission_authority_text: Mapped[str | None] = mapped_column(Text)
    application_deadline: Mapped[date | None] = mapped_column(Date)  # always NULL
    application_text_mentions_date: Mapped[bool | None] = mapped_column(Boolean)
    benefit_states_rupee_amount: Mapped[bool | None] = mapped_column(Boolean)
    eligibility_condition_count: Mapped[int | None] = mapped_column(Integer)
    eligibility_structured_count: Mapped[int | None] = mapped_column(Integer)
    eligibility_self_declaration_count: Mapped[int | None] = mapped_column(Integer)
    eligibility_structured_share: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    eligibility_attributes: Mapped[str | None] = mapped_column(Text)
    eligibility_complexity: Mapped[str | None] = mapped_column(Text)
    eligibility_flags: Mapped[str | None] = mapped_column(Text)
    applicant_group_headers: Mapped[str | None] = mapped_column(Text)
    open_to_all_statement: Mapped[bool | None] = mapped_column(Boolean)
    flagged_condition_count: Mapped[int | None] = mapped_column(Integer)
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        VerificationLevel, nullable=False, server_default=text("'UNVERIFIED'")
    )
    result_display_policy: Mapped[str | None] = mapped_column(Text)
    verification_priority_tier: Mapped[str | None] = mapped_column(Text)
    verification_priority_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    high_reach_note: Mapped[str | None] = mapped_column(Text)
    data_source: Mapped[str | None] = mapped_column(Text)
    pipeline_version: Mapped[str | None] = mapped_column(Text)


# ------------------------------------------------------------------ sources
class SchemeSource(Base):
    __tablename__ = "scheme_sources"

    source_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    source_label: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_domain: Mapped[str | None] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    file_format: Mapped[str | None] = mapped_column(Text)
    is_official: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_application_link: Mapped[bool] = mapped_column(Boolean, nullable=False)
    url_syntax_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'not_checked'")
    )
    link_order: Mapped[int] = mapped_column(Integer, nullable=False)


# ------------------------------------------------------------------ citable text sections
class SchemeSection(Base):
    __tablename__ = "scheme_sections"
    __table_args__ = (
        CheckConstraint(
            "section_type IN ('description','eligibility','benefits','documents',"
            "'application_process','faq')"
        ),
    )

    section_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    section_type: Mapped[str] = mapped_column(Text, nullable=False)
    section_title: Mapped[str | None] = mapped_column(Text)
    section_order: Mapped[int] = mapped_column(Integer, nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    cleaned_text: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int | None] = mapped_column(Integer)
    source_field: Mapped[str | None] = mapped_column(Text)
    source_reference: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'en'"))
    translation_status: Mapped[str | None] = mapped_column(Text)
    extraction_status: Mapped[str | None] = mapped_column(Text)
    contains_html_original: Mapped[bool | None] = mapped_column(Boolean)
    search_tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', coalesce(section_title,'') || ' ' || cleaned_text)",
            persisted=True,
        ),
        nullable=True,
    )


# ------------------------------------------------------------------ eligibility logic
class SchemeConditionGroup(Base):
    __tablename__ = "scheme_condition_groups"
    __table_args__ = (CheckConstraint("logical_operator IN ('AND','OR')"),)

    group_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    parent_group_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey(_GROUPS_FK, deferrable=True, initially="DEFERRED")
    )
    logical_operator: Mapped[str] = mapped_column(Text, nullable=False)
    group_role: Mapped[str] = mapped_column(Text, nullable=False)
    applicant_group: Mapped[str] = mapped_column(Text, nullable=False)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False)
    group_label: Mapped[str | None] = mapped_column(Text)
    original_source_text: Mapped[str | None] = mapped_column(Text)
    source_section_id: Mapped[str | None] = mapped_column(Text, ForeignKey(_SECTIONS_FK))
    review_status: Mapped[str] = mapped_column(Text, nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(
        VerificationLevel, nullable=False, server_default=text("'UNVERIFIED'")
    )


class SchemeCondition(Base):
    __tablename__ = "scheme_conditions"
    __table_args__ = (
        CheckConstraint(
            "operator IN ('equals','not_equals','greater_than','greater_than_or_equal','less_than',"
            "'less_than_or_equal','between','in','not_in','exists','not_exists')"
        ),
        CheckConstraint("evaluation_mode IN ('profile_attribute','self_declaration')"),
        CheckConstraint("extraction_confidence BETWEEN 0 AND 1"),
        CheckConstraint("evaluation_mode = 'self_declaration' OR comparison_value IS NOT NULL"),
        CheckConstraint(
            "operator <> 'between' OR (jsonb_typeof(comparison_value) = 'array' "
            "AND jsonb_array_length(comparison_value) = 2)"
        ),
        CheckConstraint(
            "operator NOT IN ('in','not_in') OR jsonb_typeof(comparison_value) = 'array'"
        ),
    )

    condition_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    applicant_group: Mapped[str] = mapped_column(Text, nullable=False)
    attribute: Mapped[str] = mapped_column(Text, nullable=False)
    operator: Mapped[str] = mapped_column(Text, nullable=False)
    comparison_value: Mapped[Any] = mapped_column(JSONB, nullable=True)
    value_type: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str | None] = mapped_column(Text)
    evaluation_mode: Mapped[str] = mapped_column(Text, nullable=False)
    logical_group_id: Mapped[str] = mapped_column(Text, ForeignKey(_GROUPS_FK), nullable=False)
    parent_group_id: Mapped[str | None] = mapped_column(Text, ForeignKey(_GROUPS_FK))
    logical_operator: Mapped[str | None] = mapped_column(Text)
    is_mandatory: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_exclusion: Mapped[bool] = mapped_column(Boolean, nullable=False)
    original_source_sentence: Mapped[str] = mapped_column(Text, nullable=False)
    source_section_id: Mapped[str | None] = mapped_column(Text, ForeignKey(_SECTIONS_FK))
    extraction_method: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_rule: Mapped[str | None] = mapped_column(Text)
    extraction_confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    extraction_notes: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(Text, nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text)
    verification_status: Mapped[str] = mapped_column(
        VerificationLevel, nullable=False, server_default=text("'UNVERIFIED'")
    )


# ------------------------------------------------------------------ readiness
class DocumentRequired(Base):
    __tablename__ = "documents_required"
    __table_args__ = (CheckConstraint("requirement_type IN ('mandatory','optional','conditional')"),)

    document_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    document_name: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_document_type: Mapped[str] = mapped_column(Text, nullable=False)
    alternative_document_types: Mapped[str | None] = mapped_column(Text)
    satisfies_with_any_one: Mapped[bool] = mapped_column(Boolean, nullable=False)
    requirement_type: Mapped[str] = mapped_column(Text, nullable=False)
    applicable_condition: Mapped[str | None] = mapped_column(Text)
    context_heading: Mapped[str | None] = mapped_column(Text)
    original_source_sentence: Mapped[str] = mapped_column(Text, nullable=False)
    source_section_id: Mapped[str | None] = mapped_column(Text, ForeignKey(_SECTIONS_FK))
    split_from_multi_document_line: Mapped[bool | None] = mapped_column(Boolean)
    include_in_checklist: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checklist_key: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    review_status: Mapped[str | None] = mapped_column(Text)
    is_duplicate_within_scheme: Mapped[bool | None] = mapped_column(Boolean)


class SchemeApplicationStep(Base):
    __tablename__ = "scheme_application_steps"

    step_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    application_mode: Mapped[str | None] = mapped_column(Text)
    sub_heading: Mapped[str | None] = mapped_column(Text)
    entry_kind: Mapped[str | None] = mapped_column(Text)
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    original_marker: Mapped[str | None] = mapped_column(Text)
    step_text: Mapped[str] = mapped_column(Text, nullable=False)
    step_detail: Mapped[str | None] = mapped_column(Text)
    contains_url: Mapped[bool | None] = mapped_column(Boolean)
    mentions_date: Mapped[bool | None] = mapped_column(Boolean)
    source_section_id: Mapped[str | None] = mapped_column(Text, ForeignKey(_SECTIONS_FK))


class SchemeBenefit(Base):
    __tablename__ = "scheme_benefits"

    benefit_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    benefit_order: Mapped[int] = mapped_column(Integer, nullable=False)
    benefit_type: Mapped[str] = mapped_column(Text, nullable=False)
    is_monetary: Mapped[bool] = mapped_column(Boolean, nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    minimum_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    maximum_amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    amounts_mentioned: Mapped[str | None] = mapped_column(Text)
    percentage: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    interest_rate: Mapped[Decimal | None] = mapped_column(Numeric(7, 3))
    frequency: Mapped[str | None] = mapped_column(Text)
    duration: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str | None] = mapped_column(Text)
    conditions: Mapped[str | None] = mapped_column(Text)
    amount_basis: Mapped[str | None] = mapped_column(Text)
    is_derived_estimate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    benefit_text: Mapped[str] = mapped_column(Text, nullable=False)
    original_source_sentence: Mapped[str] = mapped_column(Text, nullable=False)
    source_section_id: Mapped[str | None] = mapped_column(Text, ForeignKey(_SECTIONS_FK))
    extraction_flags: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    review_status: Mapped[str | None] = mapped_column(Text)


class SchemeFaq(Base):
    __tablename__ = "scheme_faqs"

    faq_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str] = _scheme_fk()
    faq_order: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text)
    pair_status: Mapped[str] = mapped_column(Text, nullable=False)
    section_id: Mapped[str] = mapped_column(Text, ForeignKey(_SECTIONS_FK), nullable=False)
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'en'"))


class SchemeCategory(Base):
    __tablename__ = "scheme_categories"
    __table_args__ = (CheckConstraint("mapping_type IN ('category','subcategory','tag')"),)

    mapping_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    scheme_id: Mapped[str] = _scheme_fk()
    mapping_type: Mapped[str] = mapped_column(Text, nullable=False)
    value_original: Mapped[str] = mapped_column(Text, nullable=False)
    value_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    value_display: Mapped[str | None] = mapped_column(Text)


class SchemeBeneficiary(Base):
    __tablename__ = "scheme_beneficiaries"

    mapping_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    scheme_id: Mapped[str] = _scheme_fk()
    beneficiary_label_original: Mapped[str | None] = mapped_column(Text)
    beneficiary_type: Mapped[str] = mapped_column(Text, nullable=False)
    applicant_class: Mapped[str] = mapped_column(Text, nullable=False)
    mapping_source: Mapped[str] = mapped_column(Text, nullable=False)


# ------------------------------------------------------------------ quality, lineage, verification
class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"
    __table_args__ = (CheckConstraint("severity IN ('low','medium','high')"),)

    issue_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str | None] = _scheme_fk(nullable=True)
    table_name: Mapped[str | None] = mapped_column(Text)
    record_id: Mapped[str | None] = mapped_column(Text)
    field_name: Mapped[str | None] = mapped_column(Text)
    issue_type: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    original_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    action_taken: Mapped[str | None] = mapped_column(Text)
    review_status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'open'"))
    phase: Mapped[str | None] = mapped_column(Text)


class TransformationLog(Base):
    __tablename__ = "transformation_log"

    log_id: Mapped[str] = mapped_column(Text, primary_key=True)
    scheme_id: Mapped[str | None] = _scheme_fk(nullable=True)
    table_name: Mapped[str | None] = mapped_column(Text)
    field_name: Mapped[str | None] = mapped_column(Text)
    transformation: Mapped[str] = mapped_column(Text, nullable=False)
    original_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    phase: Mapped[str | None] = mapped_column(Text)


class VerificationEvent(Base):
    __tablename__ = "verification_events"

    event_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scheme_id: Mapped[str] = _scheme_fk()
    condition_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("schemesense.scheme_conditions.condition_id", ondelete="CASCADE")
    )
    previous_status: Mapped[str] = mapped_column(VerificationLevel, nullable=False)
    new_status: Mapped[str] = mapped_column(VerificationLevel, nullable=False)
    reviewer: Mapped[str] = mapped_column(Text, nullable=False)
    checked_source_url: Mapped[str | None] = mapped_column(Text)
    evidence_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


# ------------------------------------------------------------------ multilingual
class Translation(Base):
    __tablename__ = "translations"
    __table_args__ = (
        CheckConstraint("quality_status IN ('machine_unreviewed','human_reviewed','rejected')"),
        UniqueConstraint(
            "source_table",
            "source_record_id",
            "source_field",
            "target_language",
            "source_text_hash",
        ),
    )

    translation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_table: Mapped[str] = mapped_column(Text, nullable=False)
    source_record_id: Mapped[str] = mapped_column(Text, nullable=False)
    source_field: Mapped[str] = mapped_column(Text, nullable=False)
    source_text_hash: Mapped[str] = mapped_column(Text, nullable=False)
    target_language: Mapped[str] = mapped_column(Text, nullable=False)
    translated_text: Mapped[str] = mapped_column(Text, nullable=False)
    translation_engine: Mapped[str | None] = mapped_column(Text)
    engine_version: Mapped[str | None] = mapped_column(Text)
    glossary_version: Mapped[str | None] = mapped_column(Text)
    quality_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'machine_unreviewed'")
    )
    reviewer: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


# ------------------------------------------------------------------ pgvector (Alembic 0002)
class SchemeEmbedding(Base):
    __tablename__ = "scheme_embeddings"

    section_id: Mapped[str] = mapped_column(
        Text, ForeignKey(_SECTIONS_FK, ondelete="CASCADE"), primary_key=True
    )
    model_name: Mapped[str] = mapped_column(Text, primary_key=True)
    model_version: Mapped[str | None] = mapped_column(Text)
    embedded_text_hash: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(get_settings().embedding_dim), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


# The 11 tables loaded from CSV, in import.sql order (the seed parses import.sql itself;
# this list is used by /api/health and tests).
DATA_TABLES: tuple[str, ...] = (
    "schemes",
    "scheme_sources",
    "scheme_sections",
    "scheme_condition_groups",
    "scheme_conditions",
    "documents_required",
    "scheme_application_steps",
    "scheme_benefits",
    "scheme_faqs",
    "scheme_categories",
    "scheme_beneficiaries",
)
