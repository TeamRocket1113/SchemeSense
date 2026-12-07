// Types mirror the backend Pydantic response models (backend/app/api/*.py).

export type Tri = "PASS" | "FAIL" | "UNKNOWN";
export type Status =
  | "ELIGIBLE"
  | "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED"
  | "POSSIBLY_ELIGIBLE"
  | "NOT_ELIGIBLE"
  | "NOT_APPLICABLE";
export type Lang = "en" | "hi" | "ta";
export type ReqLevel = "mandatory" | "conditional" | "optional";

export type ProfileValue = string | number | boolean | string[] | null;
export type Profile = {
  applicant_type?: string;
  include_non_individual?: boolean;
  declarations?: Record<string, boolean>;
  [attribute: string]: ProfileValue | Record<string, boolean> | undefined;
};

export type AllowedValue = { value: string; label: string };
export type InputType = "number" | "boolean" | "enum" | "enum_list";
export type ProfileField = {
  attribute: string;
  label: string;
  question_text: string;
  input_type: InputType;
  unit: string | null;
  is_list: boolean;
  allowed_values: AllowedValue[];
  is_fixed: boolean;
  is_sensitive: boolean;
  is_shared_household: boolean;
  group: string;
};

export type ConditionView = {
  condition_id: string;
  group_id: string;
  attribute: string;
  attribute_label: string;
  operator: string;
  requirement: unknown;
  unit: string | null;
  requirement_text: string;
  user_value: unknown;
  user_value_text: string | null;
  result: Tri;
  result_label: string;
  note: string | null;
  reason_text: string | null;
  is_mandatory: boolean;
  is_exclusion: boolean;
  evaluation_mode: "profile_attribute" | "self_declaration";
  question_text: string | null;
  original_source_sentence: string;
  source_section_id: string | null;
  extraction_confidence: number;
  verification_status: string;
  line: string;
};

export type SchemeCard = {
  scheme_id: string;
  slug: string;
  scheme_name: string;
  state: string;
  level: string;
  categories: string[];
  benefit_types: string[];
  status: Status;
  display_label: string;
  verification_status: string;
  no_rules_extracted: boolean | null;
  reason: string | null;
  failed_conditions: ConditionView[];
  unknown_conditions: ConditionView[];
  counts: { pass: number; fail: number; unknown: number };
  apply_url: string | null;
  official_info_url: string | null;
  deadline_note: string | null;
};

export type EvaluateResponse = {
  evaluated_count: number;
  totals: { likely_eligible: number; possibly_eligible: number; not_eligible: number; not_applicable: number };
  likely_eligible: SchemeCard[];
  possibly_eligible: SchemeCard[];
  not_eligible: SchemeCard[];
  not_applicable_count: number;
  disclaimers: Record<string, string>;
};

export type Filters = {
  state?: string | null;
  categories?: string[];
  level?: "Central" | "State/UT" | null;
  include_non_individual?: boolean;
};

export type GroupNode = {
  group_id: string;
  operator: "AND" | "OR";
  role: string;
  label_text: string;
  group_label: string | null;
  is_mandatory: boolean;
  result: Tri;
  original_source_text: string | null;
  source_section_id: string | null;
  conditions: ConditionView[];
  children: GroupNode[];
};

export type ExplainResponse = {
  scheme: SchemeCard;
  roots: GroupNode[];
  self_declarations: ConditionView[];
  disclaimers: Record<string, string>;
};

export type FlippedCondition = {
  condition_id: string; attribute: string; attribute_label: string; requirement_text: string;
  is_mandatory: boolean; before: Tri; after: Tri; line: string;
  original_source_sentence: string; source_section_id: string | null;
};
export type WhatIfResponse = {
  changes_applied: {
    attribute: string; attribute_label: string; from: unknown; to: unknown;
    from_text: string | null; to_text: string | null; is_fixed_attribute: boolean;
  }[];
  evaluated_count: number;
  scheme_changes: {
    scheme_id: string; scheme_name: string; before: Status; after: Status; flipped_conditions: FlippedCondition[];
  }[];
  summary: {
    schemes_changed: number; no_longer_failing: number; to_likely: number; to_possibly: number;
    newly_failing: number; transitions: Record<string, number>;
  };
  disclaimer: string;
};

export type Suggestion = {
  attribute: string; attribute_label: string; direction: "at_most" | "at_least";
  value: unknown; value_text: string; current_value: unknown; current_value_text: string | null;
  is_fixed_attribute: boolean; failing_conditions_targeted: number; schemes_no_longer_failing: number;
  to_likely: number; to_possibly: number; newly_failing: number; scheme_ids: string[];
  sentence: string; note: string | null;
};
export type SuggestionsResponse = { changeable: Suggestion[]; fixed: Suggestion[]; evaluated_count: number; disclaimer: string };

export type Question = {
  attribute: string; label: string; question_text: string; input_type: InputType; unit: string | null;
  is_list: boolean; allowed_values: AllowedValue[]; is_fixed: boolean; is_sensitive: boolean;
};
export type FollowUpQuestion = Question & { resolves_count: number; why_text: string };
export type FollowUpResponse = {
  question: FollowUpQuestion | null;
  ranking: { attribute: string; label: string; count: number }[];
  possibly_eligible_count: number;
  done: boolean;
};

export type DeadlineNote = { text: string; url: string | null };
export type PrimaryAction = { kind: "apply" | "official"; label: string; url: string };
export type Links = { apply_url: string | null; official_info_url: string | null; primary_action: PrimaryAction | null };

export type SchemeSummary = Links & {
  scheme_id: string; slug: string; scheme_name: string; short_title: string | null; state: string; level: string;
  categories: string[]; brief_description: string | null; applicant_classes: string[];
  evaluate_for_individual_profile: boolean; verification_status: string; deadline_note: DeadlineNote | null;
};

export type Benefit = {
  benefit_id: string; benefit_order: number; benefit_type: string; is_monetary: boolean;
  amount: number | null; minimum_amount: number | null; maximum_amount: number | null;
  frequency: string | null; duration: string | null; amount_basis: string | null; conditions: string | null;
  benefit_text: string; original_source_sentence: string; source_section_id: string | null;
  is_scheme_outlay: boolean; amount_stated: boolean; amount_text: string | null;
};
export type Step = {
  step_id: string; step_number: number; original_marker: string | null; sub_heading: string | null;
  step_text: string; step_detail: string | null; contains_url: boolean; mentions_date: boolean;
  source_section_id: string | null;
};
export type EntryKind = "step" | "description" | "note" | "contact" | "tracking";
export type Mode = "online" | "offline" | "unspecified";
export type ByMode = Partial<Record<Mode, Partial<Record<EntryKind, Step[]>>>>;

export type RequiredBy = {
  scheme_id: string; scheme_name: string; slug: string; requirement_type: ReqLevel; requirement_types: ReqLevel[];
  document_names: string[]; applicable_conditions: string[]; satisfies_with_any_one: boolean;
  source_section_ids: string[]; document_ids: string[]; member_ids?: string[];
};
export type ChecklistItem = {
  checklist_key: string; display_name: string; requirement_level: ReqLevel; requirement_types: ReqLevel[];
  scheme_count: number; required_by: RequiredBy[]; satisfies_with_any_one: boolean;
  alternatives: { checklist_key: string; display_name: string }[]; applicable_conditions: string[];
  example_wording: string[]; source_section_ids: string[];
  needed_by?: { member_id: string; scheme_id: string; scheme_name: string; requirement_type: ReqLevel }[];
  member_ids?: string[];
};
export type ChecklistScheme = Links & {
  scheme_id: string; slug: string; scheme_name: string; deadline_note: DeadlineNote | null; by_mode: ByMode;
  member_ids?: string[];
};
export type ChecklistResponse = {
  items: ChecklistItem[]; schemes: ChecklistScheme[];
  counts: Record<"mandatory" | "conditional" | "optional" | "total", number>;
  disclaimers: Record<string, string>;
};

export type Source = {
  source_id: string; source_label: string | null; source_url: string; source_domain: string | null;
  source_type: string; type_label: string; file_format: string | null; is_official: boolean;
  is_application_link: boolean; source_status: string; link_order: number;
};
export type Section = {
  section_id: string; section_type: string; section_title: string | null; section_order: number;
  cleaned_text: string; language: string; anchor: string;
};
export type SchemeDetail = {
  scheme_id: string; slug: string; scheme_name: string; short_title: string | null; state: string;
  state_type: string; level: string; department: string | null;
  categories: { value: string; display: string }[]; subcategories: string[]; tags: string[];
  applicant_classes: string[]; evaluate_for_individual_profile: boolean;
  verification_badge: { status: string; label: string; note: string };
  links: Links; deadline_note: DeadlineNote | null;
  overview: { brief_description: string | null; description: string | null; target_beneficiaries: string | null; section_ids: string[] };
  benefits: { items: Benefit[]; states_rupee_amount: boolean; section_ids: string[] };
  eligibility: { condition_count: number | null; structured_count: number | null; self_declaration_count: number | null; complexity: string | null; section_ids: string[] };
  application: { modes: string | null; submission_authority_text: string | null; by_mode: ByMode; section_ids: string[] };
  documents: { items: ChecklistItem[]; section_ids: string[] };
  faqs: { faq_id: string; faq_order: number; question: string; answer: string | null; pair_status: string; section_id: string; anchor: string }[];
  sources: Record<"official" | "application" | "guidelines" | "help" | "other", Source[]>;
  sections: Section[];
  disclaimers: Record<string, string>;
};

export type FilterValue = { value: string; display: string; count: number };
export type StateValue = FilterValue & { state_type: string; level: string };

export type SearchResponse = {
  query: string; mode: "hybrid" | "keyword_only"; state_from_query: string | null;
  vector: { used: boolean; reason: string | null };
  items: {
    scheme_id: string; slug: string; scheme_name: string; state: string; level: string; categories: string[];
    category_values: string[]; primary_action: PrimaryAction | null; score: number;
    sections: { section_id: string; section_type: string; title: string | null; snippet_html: string; anchor: string }[];
  }[];
  latency_ms: number;
};

export type LifeEvent = {
  id: string; title: string; icon: string; description: string;
  prefill: Record<string, ProfileValue>; add_to_lists: Record<string, string[]>; prompts: string[];
  filters: { categories: string[]; level: "Central" | "State/UT" | null };
};
export type LifeEventApply = {
  event_id: string; proposed_profile: Profile;
  changed_fields: { attribute: string; from: unknown; to: unknown }[];
  prompts: Question[];
  filters: LifeEvent["filters"]; note: string;
};

export type SchemeRef = { scheme_id: string; scheme_name: string; slug: string };
export type CombinationWarning = {
  scheme_with_clause: SchemeRef; other_schemes: SchemeRef[]; clause_type: string; benefit_values: string[];
  clause_text: string; condition_id: string; source_section_id: string | null; anchor: string | null;
  official_info_url: string | null; message: string;
};
export type CombinationResponse = {
  scholarship_ids: string[]; non_scholarship_ids: string[];
  warnings: CombinationWarning[];
  estimates: (SchemeRef & {
    official_info_url: string | null; amount_stated: boolean; amount_note: string | null;
    ranges: {
      frequency: string | null; benefit_type: string; min: number | null; max: number | null; label: "estimate"; text: string;
      sources: { benefit_id: string; original_source_sentence: string; source_section_id: string | null; anchor: string | null }[];
    }[];
    outlay_items: { benefit_id: string; note: string; original_source_sentence: string }[];
  })[];
  combined: { frequency: string; min: number | null; max: number | null; label: string; text: string; scheme_ids: string[] }[];
  combined_excluded_scheme_ids: string[];
  disclaimers: Record<string, string>;
};

export type UnlocksResponse = {
  basis: string; scheme_count: number;
  items: {
    checklist_key: string; display_name: string; unlocks_count: number; mandatory_count: number;
    schemes: (SchemeRef & { requirement_type: ReqLevel })[];
    evidences: { attribute: string; label: string; conditions_count: number }[];
  }[];
};
export type GraphNodeT = { id: string; type: "scheme" | "document" | "attribute"; key: string; label: string; scheme_count?: number | null };
export type GraphEdgeT = {
  id: string; source: string; target: string; kind: "requires" | "has_condition" | "evidences";
  requirement_type?: ReqLevel | null; mandatory?: boolean | null;
};
export type SubgraphResponse = { nodes: GraphNodeT[]; edges: GraphEdgeT[]; truncated: boolean; total_nodes: number; max_nodes: number };

export type Member = Profile & { member_id: string; label: string; relation?: string | null };
export type Household = { shared: Profile; members: Member[] };
export type HouseholdQuestion = FollowUpQuestion & { level: "shared" | "member"; member_id: string | null; member_label: string | null };
export type HouseholdEvaluateResponse = {
  members: { member_id: string; label: string; relation: string | null; overridden_shared: string[]; results: EvaluateResponse }[];
  combined: {
    scheme_id: string; scheme_name: string;
    likely_eligible: { member_id: string; label: string; status: Status }[];
    possibly_eligible: { member_id: string; label: string; status: Status }[];
  }[];
  follow_up: {
    question: HouseholdQuestion | null;
    ranking: { attribute: string; label: string; level: string; member_id: string | null; member_label: string | null; count: number }[];
    possibly_eligible_pairs: number; done: boolean;
  };
  disclaimers: Record<string, string>;
};

export type ChatCitation = { n: number; section_id: string; scheme_id: string; scheme_name: string; section_type: string; quote: string; href: string };
export type ChatAction = {
  type: "open_scheme" | "open_official" | "apply" | "view_eligibility" | "add_to_checklist" | "open_checklist" | "run_what_if" | "answer_follow_up" | "search";
  label: string; scheme_id?: string | null; slug?: string | null; section_id?: string | null; url?: string | null;
  href?: string | null; attribute?: string | null; value?: unknown; query?: string | null; filters?: Record<string, unknown> | null;
};
export type ChatFinal = {
  answer_markdown: string; citations: ChatCitation[]; actions: ChatAction[]; not_in_source: boolean; intent: string;
  disclaimers: Record<string, string>;
  language: "en" | "hi" | "ta";
  answer_language: "en" | "hi" | "ta";
  translation: { engine: string | null; claims_translated: number; claims_in_english: number } | null;
};

export type TranslatorStatus = { engine: string; available: boolean; reason: string | null; glossary_version: string };

export type SectionTranslation = {
  section_id: string; scheme_id: string; english_text: string; translated_text: string | null;
  target_language: "hi" | "ta"; status: "translated" | "cached" | "rejected" | "unavailable";
  engine: string | null; quality_status: string | null; rejected_reason: string | null; note: string | null;
};
