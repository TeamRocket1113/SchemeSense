# SchemeSense data dictionary

All tables are keyed to `schemes.scheme_id`, the original 24-character id from the source CSV. Join to the old dataset by `slug`, never by `scheme_id`. Booleans are `true`/`false`, and empty cells are NULL. Pipe `|` separates lists inside text columns.

**Status vocabularies**

- `verification_status` (scheme, group, condition): `UNVERIFIED` | `REVIEWED` | `VERIFIED`. Everything is delivered as UNVERIFIED. Only a person who has checked the record against the official source may set VERIFIED; record that in `verification_events`.
- `review_status` (extracted rows): `not_reviewed` | `flagged_for_review`. Reviewers add `reviewed_ok`, `reviewed_corrected` or `rejected`. Extraction confidence is not verification.

---

## schemes (3,534 rows, one per scheme)

| column | meaning |
|---|---|
| scheme_id, slug | original identifiers (unique) |
| scheme_name / scheme_name_original | trimmed name; the original is stored only when whitespace changed |
| short_title, department | as in source (whitespace-normalised) |
| state, state_type | original state; `national` for Pan India, otherwise `state` or `union_territory` |
| level / level_original | **derived** `Central` (Pan India) or `State/UT`; the original label when it differed |
| categories, subcategories, tags | pipe lists (normalised rows are in `scheme_categories`); subcategories longer than 80 characters, i.e. leaked description text, are dropped from this list and logged |
| target_beneficiaries | original value, unchanged |
| target_beneficiaries_status | `ok`, `category_values_in_beneficiary_field` or `free_text_leaked_into_beneficiary_field` (+ `inferred:<class>`) |
| applicant_classes | pipe list from {individual, business, organisation, institution, group, government, community} |
| evaluate_for_individual_profile | true when applicant_classes includes `individual`. False schemes (462) are excluded from personal results by default |
| brief_description, description | cleaned text |
| apply_url, apply_url_type, apply_source_id | first application portal, otherwise application form (official domains first). NULL when the scheme has only guidelines or official pages (2,269 schemes); in that case use official_info_url |
| official_info_url / official_info_source_id | official website › scheme details › guidelines › first link |
| guidelines_url, has_official_source, source_count | from `scheme_sources` |
| application_modes | online / offline / both / unspecified, inferred from the steps |
| submission_authority_text | phrase after "submit … to/at" when present (low confidence, for display only) |
| application_deadline | **always NULL**; deadlines are never inferred. Link to the official page instead |
| application_text_mentions_date | the application text contains a date-like phrase; show "check the official page for dates" |
| benefit_states_rupee_amount | at least one benefit item states a rupee amount |
| eligibility_condition_count / _structured_count / _self_declaration_count / _structured_share | counts from `scheme_conditions` |
| eligibility_attributes | structured attributes used |
| eligibility_complexity | `simple`, `moderate` (more than 8 conditions) or `complex` (nested lists, OR, scope rules, scenarios or multiple applicant groups) |
| eligibility_flags | e.g. short/long/generic text, multiple_applicant_groups, conditional_scope_implication, no_structured_conditions |
| applicant_group_headers | header lines that split applicant groups |
| open_to_all_statement | text says anyone can apply |
| flagged_condition_count, review_required | review-pipeline indicators |
| verification_status, result_display_policy | UNVERIFIED; "Likely eligible - verification required" |
| verification_priority_tier / _score | 1 education and scholarships; 2 Central individual schemes; 3 state individual schemes in broad welfare categories. The score favours structured, simple schemes (cheaper to verify) and larger-coverage states. **Reach is a proxy**: the source has no population data |

## scheme_condition_groups (logic tree)

| column | meaning |
|---|---|
| group_id | `<scheme_id>-gNNN` |
| parent_group_id | NULL for roots |
| logical_operator | `AND` / `OR` |
| group_role | `root`, `clause` (AND of one sentence's conditions), `clause_or`, `conditional_scope` (implication `OR(NOT scope, requirement)`), `conditional_scope_body`, `nested_list_all`, `nested_list_any`, `nested_list_ambiguous`, `nested_intro`, `exclusion_list`, `labelled_scenarios` (OR) / `scenario` |
| applicant_group | roots only matter here; the engine evaluates the roots whose list contains the user's applicant type |
| is_mandatory | non-mandatory groups are ignored in the decision but shown |
| group_label, original_source_text, source_section_id | evidence |
| review_status, review_reason, verification_status | review state |

**Evaluation:** every applicable root must PASS (AND across roots). Children are combined with the group operator using three-valued logic. Non-mandatory members are skipped.

## scheme_conditions (atomic rules)

| column | meaning |
|---|---|
| condition_id | `<scheme_id>-cNNN` |
| applicant_group | inherited from the root |
| attribute | see the vocabulary below; `other_special_conditions` and `family_member_*` are mostly self-declarations |
| operator | equals, not_equals, greater_than, greater_than_or_equal, less_than, less_than_or_equal, between, in, not_in, exists, not_exists. **The operator always states what must hold to PASS**: exclusions are already negated |
| comparison_value | JSON: a number, `[min,max]` (inclusive), a list of enums, a boolean or a string; NULL for self-declarations |
| value_type | number, number_range, enum, enum_list, boolean, ordinal, self_declaration |
| unit | years, INR, percent, hectare, acre, bigha… (land units are not converted except hectare and acre) |
| evaluation_mode | `profile_attribute` (computed from profile) or `self_declaration` (answered per condition by the user) |
| logical_group_id / parent_group_id / logical_operator | position in the tree; logical_operator is the operator of `logical_group_id` |
| is_mandatory | false for preference, priority or earmark wording and for eligibility-expansion clauses |
| is_exclusion | the rule came from disqualifying wording |
| original_source_sentence, source_section_id | evidence to quote next to every PASS, FAIL or UNKNOWN |
| extraction_method, extraction_rule, extraction_confidence, extraction_notes | provenance (`rule_based_regex`) |
| review_status, review_reason, verification_status | review state |

### Profile contract used by the engine

A profile is a dict of attribute → value. Missing key → UNKNOWN. A list-valued attribute (`occupation`, `registration_status`, `existing_benefits`) must be given as a list; an empty list means "none", which is different from missing. `declarations: {condition_id: true|false}` answers self-declarations. `applicant_type` defaults to `individual`. Education values use the ordinal scale `class_1 … class_12 < diploma_or_iti < undergraduate < postgraduate < mphil < phd < postdoctoral`. `annual_family_income` and `annual_income` (the applicant's own) are separate attributes, and monthly variants exist, so a monthly limit is never converted to an annual one.

### Structured attribute vocabulary (as exported)

| attribute | conditions | value_type | operators used | unit | values seen (enums) |
|---|---|---|---|---|---|
| `occupation` | 2028 | enum_list | in,not_in |  | construction_worker, farmer, entrepreneur, fisher, artist, ex_serviceman, artisan, unorganised_worker, weaver, journalist, sportsperson, safai_karamchari, teacher, research_scholar |
| `student_status` | 1389 | boolean | equals,not_equals |  | true, false |
| `state` | 859 | enum_list | in,not_in |  | Tamil Nadu, Gujarat, Puducherry, Haryana, Bihar, Uttarakhand, Madhya Pradesh, West Bengal, Jharkhand, Delhi, Rajasthan, Punjab, Meghalaya, Goa |
| `social_category` | 856 | enum_list | in,not_in |  | SC, ST, OBC, BC, DNT, GENERAL, EWS, EBC, MBC, SEBC |
| `age` | 800 | number,number_range | between,greater_than,greater_than_or_equal,less_than,less_than_or_equal | years |  |
| `gender` | 736 | enum | equals,not_equals |  | female, transgender, male |
| `domicile` | 729 | enum_list | in |  | Haryana, Rajasthan, Madhya Pradesh, Gujarat, Uttarakhand, Puducherry, Kerala, Maharashtra, Jharkhand, Meghalaya, Odisha, Chhattisgarh, Bihar, Arunachal Pradesh |
| `disability` | 565 | boolean | equals,not_equals |  | true, false |
| `institution_type` | 539 | enum_list | in,not_in |  | recognised, government, government_aided, aicte_approved, ugc_recognised, private, nmc_or_medical_council_recognised |
| `annual_family_income` | 429 | number | greater_than,greater_than_or_equal,less_than,less_than_or_equal | INR |  |
| `current_course_level` | 416 | enum_list | in,not_in |  | undergraduate, postgraduate, class_12, class_10, diploma_or_iti, class_11, class_9, class_8, class_6, class_7, phd, class_1, class_5, class_4 |
| `marital_status` | 328 | enum_list | in,not_in |  | widowed, unmarried, deserted_or_separated, married, divorced |
| `education_level` | 305 | enum_list,ordinal | greater_than_or_equal,in,not_in |  | undergraduate, class_12, class_10, postgraduate, diploma_or_iti, phd, class_8, class_11, class_5, class_7, postdoctoral, class_1, class_2, class_3 |
| `registration_status` | 301 | enum_list | in,not_in |  | construction_workers_welfare_board, cooperative_society, labour_welfare_board, employment_exchange, udyam_msme |
| `existing_benefits` | 247 | enum_list | not_in |  | other_similar_scheme_benefit, other_scholarship, other_pension |
| `bpl_status` | 238 | boolean | equals |  | true, false |
| `marks_percentage` | 227 | number | greater_than,greater_than_or_equal,less_than,less_than_or_equal | percent |  |
| `citizenship` | 206 | enum | equals,not_equals |  | indian |
| `disability_percentage` | 179 | number | greater_than,greater_than_or_equal,less_than,less_than_or_equal | percent |  |
| `residence_duration_years` | 124 | number | greater_than_or_equal | years |  |
| `rural_or_urban` | 120 | enum | equals,not_equals |  | rural, urban |
| `family_member_age` | 113 | number,number_range | between,greater_than,greater_than_or_equal,less_than,less_than_or_equal | years |  |
| `annual_income` | 108 | number | greater_than,less_than,less_than_or_equal | INR |  |
| `owns_agricultural_land` | 107 | boolean | equals |  | true, false |
| `land_holding_area` | 105 | number | greater_than,greater_than_or_equal,less_than,less_than_or_equal | acre,bighectare,gunthectare,hectare |  |
| `minority_community` | 93 | boolean | equals,not_equals |  | true, false |
| `employment_status` | 89 | enum_list | in |  | unemployed |
| `monthly_income` | 59 | number | greater_than_or_equal,less_than,less_than_or_equal | INR |  |
| `government_employee` | 58 | boolean | equals |  | false, true |
| `receives_pension` | 51 | boolean | equals |  | false, true |
| `pregnant_or_lactating` | 44 | boolean | equals |  | true |
| `family_member_disability` | 32 | boolean | equals |  | true |
| `income_tax_payer` | 31 | boolean | equals |  | false, true |
| `monthly_family_income` | 29 | number | greater_than,less_than,less_than_or_equal | INR |  |
| `orphan_status` | 26 | boolean | equals,not_equals |  | true |
| `family_member_government_employee` | 24 | boolean | equals |  | true, false |
| `farmer_category` | 21 | enum_list | in |  | marginal, small |
| `religion` | 17 | enum_list | in |  | BUDDHIST, MUSLIM, CHRISTIAN, SIKH, JAIN, PARSI, ZOROASTRIAN |
| `cgpa` | 11 | number | greater_than,greater_than_or_equal | points_out_of_10 |  |
| `family_income_tax_payer` | 11 | boolean | equals |  | false, true |
| `senior_citizen` | 8 | boolean | equals |  | true |

## scheme_sections (62,785 citable passages)

`section_id` (`<scheme_id>-elig-01`, `-bene-`, `-docu-`, `-appl-`, `-desc-`, `-faq-NN`), `section_type` (description, eligibility, benefits, documents, application_process, faq), `section_title`, `section_order`, `original_text` (raw, including HTML), `cleaned_text` (for retrieval), `char_count`, `source_field`, `source_reference` (`dataset:<scheme_id>:<field>:partN`), `language` (en), `translation_status`, `extraction_status`, `contains_html_original`. Long fields are split at line or list boundaries (up to about 1,100 characters, never mid-sentence). Each FAQ pair is its own section.

## documents_required (28,531)

| column | meaning |
|---|---|
| document_name, original_source_sentence, context_heading | source wording |
| normalized_document_type | one of 28 types (aadhaar_card, income_certificate, caste_certificate, domicile_certificate, bank_account_details, passport_size_photograph, educational_marksheet_or_certificate, …), or `scheme_specific_document`, `other_as_required_by_authority`, `narrative_text_not_a_document` |
| alternative_document_types, satisfies_with_any_one | "Aadhaar / Voter ID / PAN" → any one of these |
| requirement_type | mandatory, optional or conditional; `applicable_condition` holds the triggering phrase |
| include_in_checklist | false for narrative text that leaked into the documents field (216 rows) |
| checklist_key | **merge key** across schemes: the normalised type, or `specific:<slug>` for scheme-specific documents |
| split_from_multi_document_line, confidence, review_status, is_duplicate_within_scheme | quality fields. Duplicates within a scheme usually come from separate online and offline lists |

## scheme_benefits (13,704)

benefit_type (cash_assistance, scholarship_or_stipend, loan, subsidy, interest_support, reimbursement, pension, insurance, incentive_or_award, in_kind_or_service, other), is_monetary, amount / minimum_amount / maximum_amount (INR, **only when stated**), amounts_mentioned (all rupee figures in the item), percentage, interest_rate, frequency (monthly, annual, one_time, daily, quarterly, per_semester), duration, currency, conditions (heading context), amount_basis (`stated_in_source`), is_derived_estimate (always false: nothing was estimated), benefit_text, original_source_sentence, source_section_id, extraction_flags (`multiple_amounts_in_item`, `scheme_outlay_or_implausible_amount_not_a_per_beneficiary_benefit`, …), confidence, review_status.

## scheme_application_steps (33,959)

application_mode (online, offline, unspecified), sub_heading, entry_kind (step, contact, tracking, note, description), step_number (order within the scheme), original_marker ("Step 1:", "1.", "-"), step_text, step_detail (the paragraph under a "Step N: title"), contains_url, mentions_date, source_section_id.

## scheme_sources (8,478)

source_label (original), source_url, source_domain, source_type (application_portal, application_form, guidelines, official_website, scheme_details, faq, contact, grievance, user_manual, citizen_charter, news_or_press, other, unlabelled), file_format (pdf, doc, web), is_official (gov.in, nic.in, .gov), is_application_link, url_syntax_valid, source_status (`not_checked`: links were not fetched), link_order.

## scheme_faqs (40,102)

faq_order, question, answer, pair_status (`ok` / `malformed`), section_id (the citable FAQ section). No FAQs were generated.

## scheme_categories / scheme_beneficiaries

Category, subcategory and tag rows store value_original, value_normalized (slug) and value_display (merges case variants via the slug). Beneficiary rows store the original label → `beneficiary_type` (individual, individual_artist, business_entity, industry, self_help_group, registered_society, ngo, trust, institution, government_body, village_or_community, …) and `applicant_class`. `mapping_source` = `inferred_from_eligibility_text_needs_review` for the corrupted rows.

## data_quality_issues / transformation_log

Every flagged problem has a severity (low, medium, high), the original value, the action taken and `review_status = open`. Every correction (level derivation, whitespace trimming, URL punctuation, contradiction merges and downgrades) stores the original value, the normalised value, the transformation and the reason. No record was deleted. The 69 conditions merged into others are kept in `conditions_merged_away.csv`.

## translations (empty)

Cache keyed by (source_table, source_record_id, source_field, target_language, source_text_hash), with engine, glossary_version and quality_status. See MULTILINGUAL_READINESS.md.
