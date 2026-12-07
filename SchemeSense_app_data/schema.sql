-- SchemeSense dataset schema (PostgreSQL 14+; tested on PostgreSQL 16)
-- Load order and \copy commands: see import.sql / IMPORT_INSTRUCTIONS.md
-- pgvector parts are in schema_pgvector.sql (optional, run after CREATE EXTENSION vector).

BEGIN;
CREATE SCHEMA IF NOT EXISTS schemesense;
SET search_path = schemesense, public;

CREATE TYPE verification_level AS ENUM ('UNVERIFIED', 'REVIEWED', 'VERIFIED');

-- ------------------------------------------------------------------ schemes
CREATE TABLE schemes (
  scheme_id                       varchar(24) PRIMARY KEY,
  slug                            text NOT NULL UNIQUE,
  scheme_name                     text NOT NULL,
  scheme_name_original            text,            -- set only when whitespace was normalised
  short_title                     text,
  state                           text NOT NULL,   -- 'Pan India' for Central schemes
  state_type                      text NOT NULL CHECK (state_type IN ('national','state','union_territory')),
  department                      text,
  level                           text NOT NULL CHECK (level IN ('Central','State/UT')),  -- derived from state
  level_original                  text,            -- original label when it differs
  categories                      text,            -- pipe-delimited copy; normalised in scheme_categories
  subcategories                   text,
  tags                            text,
  target_beneficiaries            text,            -- original value, unchanged
  target_beneficiaries_status     text NOT NULL,
  applicant_classes               text,            -- pipe list: individual|business|organisation|institution|group|government|community
  evaluate_for_individual_profile boolean NOT NULL,
  brief_description               text,
  description                     text,
  apply_url                       text,            -- only application_portal / application_form links
  apply_url_type                  text,
  apply_source_id                 text,
  official_info_url               text,
  official_info_source_id         text,
  guidelines_url                  text,
  has_official_source             boolean NOT NULL,
  source_count                    integer NOT NULL,
  application_modes               text,
  submission_authority_text       text,
  application_deadline            date,            -- always NULL: never inferred (link to official page)
  application_text_mentions_date  boolean,
  benefit_states_rupee_amount     boolean,
  eligibility_condition_count     integer,
  eligibility_structured_count    integer,
  eligibility_self_declaration_count integer,
  eligibility_structured_share    numeric(4,3),
  eligibility_attributes          text,
  eligibility_complexity          text CHECK (eligibility_complexity IN ('simple','moderate','complex')),
  eligibility_flags               text,
  applicant_group_headers         text,
  open_to_all_statement           boolean,
  flagged_condition_count         integer,
  review_required                 boolean NOT NULL,
  verification_status             verification_level NOT NULL DEFAULT 'UNVERIFIED',
  result_display_policy           text,
  verification_priority_tier      text,
  verification_priority_score     numeric(7,2),
  high_reach_note                 text,
  data_source                     text,
  pipeline_version                text
);
CREATE INDEX ON schemes (state);
CREATE INDEX ON schemes (level);
CREATE INDEX ON schemes (evaluate_for_individual_profile);
CREATE INDEX ON schemes (verification_priority_tier);

-- ------------------------------------------------------------------ sources
CREATE TABLE scheme_sources (
  source_id           text PRIMARY KEY,
  scheme_id           varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  source_label        text,
  source_url          text NOT NULL,
  source_domain       text,
  source_type         text NOT NULL,   -- application_portal|application_form|guidelines|official_website|scheme_details|faq|contact|grievance|user_manual|citizen_charter|news_or_press|other|unlabelled
  file_format         text,
  is_official         boolean NOT NULL,
  is_application_link boolean NOT NULL,
  url_syntax_valid    boolean NOT NULL,
  source_status       text NOT NULL DEFAULT 'not_checked',   -- live link checks not performed
  link_order          integer NOT NULL
);
CREATE INDEX ON scheme_sources (scheme_id);

-- ------------------------------------------------------------------ citable text sections (RAG units)
CREATE TABLE scheme_sections (
  section_id             text PRIMARY KEY,
  scheme_id              varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  section_type           text NOT NULL CHECK (section_type IN ('description','eligibility','benefits','documents','application_process','faq')),
  section_title          text,
  section_order          integer NOT NULL,
  original_text          text NOT NULL,
  cleaned_text           text NOT NULL,
  char_count             integer,
  source_field           text,
  source_reference       text,
  language               text NOT NULL DEFAULT 'en',
  translation_status     text,
  extraction_status      text,
  contains_html_original boolean,
  search_tsv             tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(section_title,'') || ' ' || cleaned_text)) STORED
);
CREATE INDEX ON scheme_sections (scheme_id, section_type);
CREATE INDEX scheme_sections_tsv ON scheme_sections USING gin (search_tsv);

-- ------------------------------------------------------------------ eligibility logic
CREATE TABLE scheme_condition_groups (
  group_id             text PRIMARY KEY,
  scheme_id            varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  parent_group_id      text REFERENCES scheme_condition_groups(group_id) DEFERRABLE INITIALLY DEFERRED,
  logical_operator     text NOT NULL CHECK (logical_operator IN ('AND','OR')),
  group_role           text NOT NULL,   -- root|clause|clause_or|conditional_scope|conditional_scope_body|nested_list_*|exclusion_list|labelled_scenarios|scenario|nested_intro
  applicant_group      text NOT NULL,   -- pipe list; roots are selected by applicant type
  is_mandatory         boolean NOT NULL,
  group_label          text,
  original_source_text text,
  source_section_id    text REFERENCES scheme_sections(section_id),
  review_status        text NOT NULL,
  review_reason        text,
  verification_status  verification_level NOT NULL DEFAULT 'UNVERIFIED'
);
CREATE INDEX ON scheme_condition_groups (scheme_id);
CREATE INDEX ON scheme_condition_groups (parent_group_id);

CREATE TABLE scheme_conditions (
  condition_id             text PRIMARY KEY,
  scheme_id                varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  applicant_group          text NOT NULL,
  attribute                text NOT NULL,
  operator                 text NOT NULL CHECK (operator IN ('equals','not_equals','greater_than','greater_than_or_equal','less_than',
                                                             'less_than_or_equal','between','in','not_in','exists','not_exists')),
  comparison_value         jsonb,
  value_type               text NOT NULL,
  unit                     text,
  evaluation_mode          text NOT NULL CHECK (evaluation_mode IN ('profile_attribute','self_declaration')),
  logical_group_id         text NOT NULL REFERENCES scheme_condition_groups(group_id),
  parent_group_id          text REFERENCES scheme_condition_groups(group_id),
  logical_operator         text,          -- operator of logical_group_id (denormalised for convenience; may be NULL for root members)
  is_mandatory             boolean NOT NULL,
  is_exclusion             boolean NOT NULL,
  original_source_sentence text NOT NULL,
  source_section_id        text REFERENCES scheme_sections(section_id),
  extraction_method        text NOT NULL,
  extraction_rule          text,
  extraction_confidence    numeric(3,2) NOT NULL CHECK (extraction_confidence BETWEEN 0 AND 1),
  extraction_notes         text,
  review_status            text NOT NULL,
  review_reason            text,
  verification_status      verification_level NOT NULL DEFAULT 'UNVERIFIED',
  CHECK (evaluation_mode = 'self_declaration' OR comparison_value IS NOT NULL),
  CHECK (operator <> 'between' OR (jsonb_typeof(comparison_value) = 'array' AND jsonb_array_length(comparison_value) = 2)),
  CHECK (operator NOT IN ('in','not_in') OR jsonb_typeof(comparison_value) = 'array')
);
CREATE INDEX ON scheme_conditions (scheme_id);
CREATE INDEX ON scheme_conditions (logical_group_id);
CREATE INDEX ON scheme_conditions (attribute) WHERE evaluation_mode = 'profile_attribute';

-- ------------------------------------------------------------------ readiness
CREATE TABLE documents_required (
  document_id                    text PRIMARY KEY,
  scheme_id                      varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  document_name                  text NOT NULL,
  normalized_document_type       text NOT NULL,
  alternative_document_types     text,
  satisfies_with_any_one         boolean NOT NULL,
  requirement_type               text NOT NULL CHECK (requirement_type IN ('mandatory','optional','conditional')),
  applicable_condition           text,
  context_heading                text,
  original_source_sentence       text NOT NULL,
  source_section_id              text REFERENCES scheme_sections(section_id),
  split_from_multi_document_line boolean,
  include_in_checklist           boolean NOT NULL,
  checklist_key                  text NOT NULL,   -- merge key across schemes
  confidence                     numeric(3,2),
  review_status                  text,
  is_duplicate_within_scheme     boolean
);
CREATE INDEX ON documents_required (scheme_id);
CREATE INDEX ON documents_required (checklist_key);

CREATE TABLE scheme_application_steps (
  step_id           text PRIMARY KEY,
  scheme_id         varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  application_mode  text,
  sub_heading       text,
  entry_kind        text,   -- step|contact|tracking|note|description
  step_number       integer NOT NULL,
  original_marker   text,
  step_text         text NOT NULL,
  step_detail       text,
  contains_url      boolean,
  mentions_date     boolean,
  source_section_id text REFERENCES scheme_sections(section_id)
);
CREATE INDEX ON scheme_application_steps (scheme_id, step_number);

CREATE TABLE scheme_benefits (
  benefit_id               text PRIMARY KEY,
  scheme_id                varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  benefit_order            integer NOT NULL,
  benefit_type             text NOT NULL,
  is_monetary              boolean NOT NULL,
  amount                   numeric(16,2),
  minimum_amount           numeric(16,2),
  maximum_amount           numeric(16,2),
  amounts_mentioned        text,
  percentage               numeric(7,3),
  interest_rate            numeric(7,3),
  frequency                text,
  duration                 text,
  currency                 text,
  conditions               text,
  amount_basis             text,            -- 'stated_in_source' or NULL; nothing is estimated
  is_derived_estimate      boolean NOT NULL DEFAULT false,
  benefit_text             text NOT NULL,
  original_source_sentence text NOT NULL,
  source_section_id        text REFERENCES scheme_sections(section_id),
  extraction_flags         text,
  confidence               numeric(3,2),
  review_status            text
);
CREATE INDEX ON scheme_benefits (scheme_id);

CREATE TABLE scheme_faqs (
  faq_id      text PRIMARY KEY,
  scheme_id   varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  faq_order   integer NOT NULL,
  question    text NOT NULL,
  answer      text,
  pair_status text NOT NULL,
  section_id  text NOT NULL REFERENCES scheme_sections(section_id),
  language    text NOT NULL DEFAULT 'en'
);
CREATE INDEX ON scheme_faqs (scheme_id);

CREATE TABLE scheme_categories (
  mapping_id       integer PRIMARY KEY,
  scheme_id        varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  mapping_type     text NOT NULL CHECK (mapping_type IN ('category','subcategory','tag')),
  value_original   text NOT NULL,
  value_normalized text NOT NULL,
  value_display    text
);
CREATE INDEX ON scheme_categories (mapping_type, value_normalized);
CREATE INDEX ON scheme_categories (scheme_id);

CREATE TABLE scheme_beneficiaries (
  mapping_id                 integer PRIMARY KEY,
  scheme_id                  varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  beneficiary_label_original text,
  beneficiary_type           text NOT NULL,
  applicant_class            text NOT NULL,
  mapping_source             text NOT NULL
);
CREATE INDEX ON scheme_beneficiaries (scheme_id);

-- ------------------------------------------------------------------ quality, lineage, verification
CREATE TABLE data_quality_issues (
  issue_id         text PRIMARY KEY,
  scheme_id        varchar(24) REFERENCES schemes ON DELETE CASCADE,
  table_name       text,
  record_id        text,
  field_name       text,
  issue_type       text NOT NULL,
  severity         text NOT NULL CHECK (severity IN ('low','medium','high')),
  description      text,
  original_value   text,
  normalized_value text,
  action_taken     text,
  review_status    text NOT NULL DEFAULT 'open',
  phase            text
);
CREATE INDEX ON data_quality_issues (scheme_id);
CREATE INDEX ON data_quality_issues (issue_type);

CREATE TABLE transformation_log (
  log_id           text PRIMARY KEY,
  scheme_id        varchar(24) REFERENCES schemes ON DELETE CASCADE,
  table_name       text,
  field_name       text,
  transformation   text NOT NULL,
  original_value   text,
  normalized_value text,
  reason           text,
  phase            text
);

-- Manual verification audit trail (empty at delivery: no record is verified yet)
CREATE TABLE verification_events (
  event_id          bigserial PRIMARY KEY,
  scheme_id         varchar(24) NOT NULL REFERENCES schemes ON DELETE CASCADE,
  condition_id      text REFERENCES scheme_conditions(condition_id) ON DELETE CASCADE,  -- NULL = scheme-level
  previous_status   verification_level NOT NULL,
  new_status        verification_level NOT NULL,
  reviewer          text NOT NULL,
  checked_source_url text,
  evidence_note     text,
  created_at        timestamptz NOT NULL DEFAULT now()
);

-- ------------------------------------------------------------------ multilingual
CREATE TABLE translations (
  translation_id     bigserial PRIMARY KEY,
  source_table       text NOT NULL,     -- scheme_sections | documents_required | ui_strings | explanation_cache
  source_record_id   text NOT NULL,
  source_field       text NOT NULL,
  source_text_hash   text NOT NULL,     -- sha256 of the English text; invalidates cache when source changes
  target_language    text NOT NULL,     -- BCP-47: hi, ta, ...
  translated_text    text NOT NULL,
  translation_engine text,              -- e.g. bhashini | llm:<model>
  engine_version     text,
  glossary_version   text,              -- official term glossary used (scheme names, certificates)
  quality_status     text NOT NULL DEFAULT 'machine_unreviewed' CHECK (quality_status IN ('machine_unreviewed','human_reviewed','rejected')),
  reviewer           text,
  reviewed_at        timestamptz,
  created_at         timestamptz NOT NULL DEFAULT now(),
  UNIQUE (source_table, source_record_id, source_field, target_language, source_text_hash)
);

-- ------------------------------------------------------------------ convenience views
CREATE VIEW scheme_checklist_items AS
  SELECT d.checklist_key, d.normalized_document_type, d.scheme_id, d.requirement_type, d.document_name,
         d.alternative_document_types, d.source_section_id
  FROM documents_required d WHERE d.include_in_checklist;

CREATE VIEW individual_schemes AS
  SELECT * FROM schemes WHERE evaluate_for_individual_profile;

COMMIT;
