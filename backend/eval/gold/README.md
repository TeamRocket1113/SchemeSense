# Gold files (filled by people, never by code)

The evaluation reads these files. While a file has no rows, every metric that depends on it is
**null** in `results.json`, and `REPORT.md` says why. Ground truth must come from the **official
scheme text** (the official page or guideline linked on the scheme page), not from SchemeSense's
own output. Never put test or made-up rows here; the harness tests use a temporary folder
(`EVAL_GOLD_DIR`).

Booleans accept `yes`/`no`. Lists use `;`. A blank cell means unknown, never "no".

## gold_condition_labels.csv: extraction precision / recall / F1

Pre-filled by `python -m eval.prefill_gold` with every extracted condition of the 60 individual
scholarship schemes that have the most structured conditions (1,291 rows), then extended by
`python -m eval.prefill_gold --add-profile-schemes` with the 86 conditions of the 12 schemes used
in gold_profiles.csv (append only; existing rows are never rewritten). Label those 86 first: a
scheme with every condition labelled `yes` and no missed requirement counts as "rules verified" in
the decision-accuracy split (REPORT.md section 2b). Those 86 rows (plus 3 missed-requirement rows)
carry **draft** labels made by comparing each row with the scheme's eligibility section in the
dataset, with reviewer `DRAFT-unverified`. Check each against the official page, fix it if needed and
replace the reviewer with your initials; REPORT.md shows a warning while any draft label remains. Fill in:

| column | how to fill it |
|---|---|
| gold_is_correct_yes_no | `yes` if the row states a real requirement of the official text with the right attribute, operator and value; `no` otherwise |
| gold_attribute, gold_operator, gold_value | for a `no`: what it should be (free text is fine) |
| missing_condition_text | add a **new row** (scheme_id filled, condition_id empty) for each requirement in the official text that no row captures |
| reviewer, notes | initials; anything |

A scheme counts only when **every** pre-filled row of it has a `yes` or `no`. Precision =
yes / (yes + no). Recall = yes / (yes + missed rows). F1 is their harmonic mean.

## gold_profiles.csv: decision accuracy, explanation faithfulness, follow-up

One row per (profile, scheme). Repeat the profile's attribute columns on each of its rows; they
must be identical.

| column | how to fill it |
|---|---|
| profile_id, description | an id such as `p001`; a short description |
| state … occupation | the applicant; leave a cell blank when the applicant does not know or did not say. Values use the vocabulary in `SchemeSense_app_data/DATA_DICTIONARY.md`; `occupation` is a `;` list, `none` for an empty list |
| other_attributes_json | any other profile attribute as JSON, e.g. `{"domicile": "Tamil Nadu", "bpl_status": true}` |
| language | `en`, `hi` or `ta` (the language the applicant uses) |
| scheme_id | the scheme being judged |
| expected_status | `ELIGIBLE`, `NOT_ELIGIBLE` or `CANNOT_TELL` (information missing). Decide from the official text |
| expected_failed_conditions | for `NOT_ELIGIBLE`: condition ids that fail, `;`-separated (needed for faithfulness) |
| expected_unknown_conditions | for `CANNOT_TELL`: condition ids that cannot be decided |
| profile_type | e.g. `eligible`, `fails_one`, `missing_info` (reports are split by it) |
| reviewer | initials |

SchemeSense's "Likely eligible — verification required" counts as ELIGIBLE, "Possibly eligible"
as CANNOT_TELL and "Not applicable" (wrong applicant type) as NOT_ELIGIBLE.

## gold_questions.csv: retrieval recall@k, chat answers

| column | how to fill it |
|---|---|
| question_id | e.g. `q001` |
| language | `en`, `hi` or `ta` |
| question | written before looking at search results |
| scheme_id | optional: the scheme page the user is on |
| gold_section_id | the section that answers it (e.g. `62f086cf0d19ad9bf55aaf8a-bene-01`); empty when nothing answers it |
| answerable | `yes`, or `no` when the scheme text does not contain the answer |
| reviewer | initials |

## gold_checklists.csv: checklist precision / recall

One row per document SchemeSense lists for a scheme (`label` = `correct` / `incorrect`), plus one
row per document the official page requires that SchemeSense misses (`missed`, checklist_key
empty, `official_document_name` filled).

## Claims (human labels per run)

`python -m eval.metrics` exports `eval/runs/<ts>/claims_to_label.csv`, with one row per answer
claim from ours, B2 and B3. Fill `label_supported` (`yes` / `no` / `partly`: does the official
scheme text support the claim?) and `label_citation_supports` (`yes` / `no` / `na`: does the
cited passage support it?), save it as `claims_labelled.csv` in the same folder, and run metrics
again for that run.
