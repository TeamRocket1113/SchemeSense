# SchemeSense evaluation — run 20261120_061230

Raw outputs: `/app/eval/runs/20261120_061230`. Metrics computed 2026-12-01T08:53:34. Every number is computed from the files named below; **null** means it could not be computed, and the reason is given. Nothing is estimated.

## Reproduce

```powershell
docker compose exec backend python -m eval.run_systems
docker compose exec backend python -m eval.metrics --run /app/eval/runs/20261120_061230 --skip-latency
```

## Setup recorded for this run

- Seed: 20261119; Python 3.11.18; Linux x86_64
- Packages: fastapi 0.115.6, sqlalchemy 2.0.36, pydantic 2.10.3, orjson 3.10.12, torch 2.5.1+cpu, sentence-transformers 3.3.1, transformers 4.46.3, networkx 3.4.2, httpx 0.28.1
- Query embedding: intfloat/multilingual-e5-base (snapshot d128750597153bb5987e10b1c3493a34e5a4502a, state ready)
- App LLM (used by `ours` and `B3` chat): {'provider': 'gemini', 'model': 'gemini-3.1-flash-lite', 'available': True}
- Baseline LLM (B2): {'provider': 'gemini', 'model': 'gemini-3.1-flash-lite', 'reason_unavailable': None} — temperature 0
- Fake LLM (tests only): False
- Gold files (sha256): gold_condition_labels.csv=21701fcc253d, gold_profiles.csv=012b4aab6514, gold_questions.csv=1f23a5d68f7a, gold_checklists.csv=d9e623978811
- Gold counts: {'profiles': 42, 'profile_scheme_rows': 42, 'questions': 46}

> **Gold status warning.** 88 of 88 gold rows are marked 'DRAFT-unverified' in the reviewer column. Every number that uses them is provisional until the rows are checked against the official scheme pages.

> **Condition-label warning.** 89 of 89 labelled rows in gold_condition_labels.csv are marked 'DRAFT-unverified'. Extraction precision/recall and the rule-based subsets of section 2b (including engine accuracy) are provisional until a person confirms those labels against the official scheme pages.

Gold facts SchemeSense's profile cannot hold (treated as unknown by ours/B1/B3; given to B2 as text), with the number of profiles that carry each:

`year_of_study` (11), `study_mode` (9), `district` (7), `first_pg_degree` (4), `institution_recognized` (4), `course` (3), `lateral_entry` (3), `school_type` (3), `highest_marks_class_10_in_school` (3), `institution_type` (3), `gate_or_gpat_qualified` (2), `notified_institution` (2), `third_sibling_availing` (2), `has_disability_certificate` (2), `mother_is_widow` (2)

Systems: **ours** run; **B1** run; **B2** run; **B3** run

Definitions: {"B1": "ELIGIBLE iff scheme is in the profile's state or Central and is for individuals", "inputs": "ours, B1 and B3 receive the structured profile attributes only; B2 also receives the gold row's other facts (keys that are not profile attributes, and values outside the data vocabulary) as free text", "B2_decision_system_prompt": "You decide whether an applicant is eligible for an Indian government scheme, using only the scheme's eligibility text and the applicant profile given. A field missing from the profile is unknown. Reply with exactly one label: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL. Use CANNOT_TELL when the profile lacks information the text requires.", "B2_qa_system_prompt": "Answer the user's question about Indian government schemes in a few sentences. Do not include links.", "B2_temperature": 0, "B3": "chat pipeline with app.chat.guard.Guard replaced by an accept-all checker", "ours_decision_mapping": {"ELIGIBLE": "ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "ELIGIBLE", "POSSIBLY_ELIGIBLE": "CANNOT_TELL", "NOT_ELIGIBLE": "NOT_ELIGIBLE", "NOT_APPLICABLE": "NOT_ELIGIBLE"}}

## 1. Condition extraction (precision / recall / F1)

Precision 0.8256 (82.6%), recall 0.9595 (96.0%), F1 0.8875 (88.8%); n = 86 labelled conditions in 12 fully labelled schemes, 3 missed-requirement rows. Source: gold_condition_labels.csv.

| State | Precision | Recall | F1 | correct / incorrect / missed |
|---|---|---|---|---|
| Pan India | 0.8750 (87.5%) | 0.9767 (97.7%) | 0.9231 (92.3%) | 42 / 6 / 1 |
| Tamil Nadu | 0.7632 (76.3%) | 0.9355 (93.5%) | 0.8406 (84.1%) | 29 / 9 / 2 |

Recall counts only requirements a reviewer listed in missing_condition_text for fully labelled schemes; by_evaluation_mode reports precision only (missed rows have no mode).

## 2. Decision accuracy

Gold: gold_profiles.csv (one row per profile × scheme). Labels: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL.

| System | Accuracy | correct / n | errors | unparsed |
|---|---|---|---|---|
| ours | 0.7619 (76.2%) | 32 / 42 | 0 | 0 |
| B1 | 0.2857 (28.6%) | 12 / 42 | 0 | 0 |
| B2 | null | – | – | null: every call failed (42 errors) |
| B3 | 0.7619 (76.2%) | 32 / 42 | 0 | 0 |

ours by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.7561 (75.6%) | 31 / 41 |

ours by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.4167 (41.7%) | 5 / 12 |
| missing_info | 0.8000 (80.0%) | 4 / 5 |
| one_fail | 0.9200 (92.0%) | 23 / 25 |

ours by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.7619 (76.2%) | 32 / 42 |

B1 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.2683 (26.8%) | 11 / 41 |

B1 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.9167 (91.7%) | 11 / 12 |
| missing_info | 0.0000 (0.0%) | 0 / 5 |
| one_fail | 0.0400 (4.0%) | 1 / 25 |

B1 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.2857 (28.6%) | 12 / 42 |

B3 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.7561 (75.6%) | 31 / 41 |

B3 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.4167 (41.7%) | 5 / 12 |
| missing_info | 0.8000 (80.0%) | 4 / 5 |
| one_fail | 0.9200 (92.0%) | 23 / 25 |

B3 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.7619 (76.2%) | 32 / 42 |

## 2b. Decision accuracy split (ours): where the errors come from

End-to-end accuracy (above) is what a user gets. The rows below split it by subsets fixed by the gold files, never by whether a row was decided correctly.

| Subset | Accuracy | correct / n | share of rows |
|---|---|---|---|
| All rows (end to end) | 0.7619 (76.2%) | 32 / 42 | 1.0000 (100.0%) |
| Profile fully expressible in SchemeSense | 1.0000 (100.0%) | 9 / 9 | 0.2143 (21.4%) |
| Profile has facts SchemeSense cannot hold | 0.6970 (69.7%) | 23 / 33 | 0.7857 (78.6%) |
| Scheme rules labelled all correct by a person | 1.0000 (100.0%) | 16 / 16 | 0.3810 (38.1%) |
| Scheme rules with a labelled error | 0.6154 (61.5%) | 16 / 26 | 0.6190 (61.9%) |
| Scheme rules not (fully) labelled | null | – / 0 | null: every gold-profile scheme is fully labelled |
| **Engine accuracy**: verified rules + expressible profile | 1.0000 (100.0%) | 8 / 8 | 0.1905 (19.1%) |

Schemes by rule verdict: {'correct': 5, 'errors': 7}.

subsets are fixed by the gold files before any outcome is seen: profile_expressible = the gold row has no fact outside SchemeSense's profile attributes or vocabulary; rules_verified_correct = every extracted condition of the scheme labelled yes in gold_condition_labels.csv and no missed requirement listed; engine_accuracy = both. A row that fails a subset is never dropped because it was decided wrongly.

## 3. Explanation faithfulness (ours)

0.5357 (53.6%): 15 of 28 explanations. for correctly decided NOT_ELIGIBLE / CANNOT_TELL rows, the explanation names exactly the gold failed / unknown conditions (by condition id, or by attribute when the gold lists attribute names).

## 4. Retrieval recall@k per language (ours, GET /api/search)

| Language | n | scheme recall@5 | scheme recall@10 | section recall@5 | section recall@10 | mode |
|---|---|---|---|---|---|---|
| en | 26 | 0.5769 (57.7%) | 0.6154 (61.5%) | 0.3462 (34.6%) | 0.3846 (38.5%) | hybrid |
| hi | 6 | 0.3333 (33.3%) | 0.3333 (33.3%) | 0.3333 (33.3%) | 0.3333 (33.3%) | hybrid |
| ta | 6 | 0.8333 (83.3%) | 0.8333 (83.3%) | 0.8333 (83.3%) | 0.8333 (83.3%) | hybrid |

scheme_recall@k: the gold section's scheme is among the top k schemes; section_recall@k: the gold section is among the sections shown for them.

## 5. Unsupported claims and citation coverage (human-labelled)

Claims exported: {'exported': 288, 'file': 'claims_to_label.csv', 'labels_read_from': 'claims_to_label.csv'}.

| System | Unsupported rate | n labelled | Citation coverage |
|---|---|---|---|
| ours | null: 144 claims exported to claims_to_label.csv; none labelled yet | – | null: 144 claims exported to claims_to_label.csv; none labelled yet |
| B2 | null: no claims from this system | – | null: B2 gives no citations |
| B3 | null: 144 claims exported to claims_to_label.csv; none labelled yet | – | null: 144 claims exported to claims_to_label.csv; none labelled yet |

Unsupported = label_supported 'no' / labelled claims ('partly' reported separately in metrics_full.json). Citation coverage = claims whose cited passage supports them (label_citation_supports 'yes') / labelled claims.

## 6. 'Not in the source' on unanswerable questions (ours)

0.0000 (0.0%): 0 of 8.

## 7. Follow-up efficiency (smart vs fixed order)

results.json uses the **gold** profiles. mean number of POSSIBLY_ELIGIBLE (unresolved) schemes in the profile's state + Central after q questions (index q = 0..N); start profile = state only; an attribute the profile has no value for is skipped and still counts as a question. Fixed order = the profile form order (app.vocab.PROFILE_FIELDS).

synthetic (5 profiles):

| after q questions | 0 | 3 | 5 | 10 | 15 | 20 | last |
|---|---|---|---|---|---|---|---|
| smart unresolved (mean) | 487.8 | 355.8 | 286.6 | 246 | 239.4 | 234.8 | 232.4 |
| fixed unresolved (mean) | 487.8 | 431.6 | 431.6 | 428 | 377.8 | 375.8 | 232.4 |

| profile | smart questions until done | questionnaire length | final unresolved | same end state |
|---|---|---|---|---|
| tn_student_full | 30 | 40 | 146 | True |
| up_student | 30 | 40 | 208 | True |
| up_farmer | 31 | 40 | 197 | True |
| up_grandparent | 28 | 40 | 165 | True |
| rj_widow | 37 | 40 | 446 | True |

gold (42 profiles):

| after q questions | 0 | 3 | 5 | 10 | 15 | 20 | last |
|---|---|---|---|---|---|---|---|
| smart unresolved (mean) | 598.48 | 399.45 | 297.5 | 194.57 | 184.57 | 184.57 | 184.36 |
| fixed unresolved (mean) | 598.48 | 512.83 | 512.83 | 512 | 464.69 | 464.69 | 184.36 |

| profile | smart questions until done | questionnaire length | final unresolved | same end state |
|---|---|---|---|---|
| P01 | 29 | 40 | 139 | True |
| P02 | 26 | 40 | 125 | True |
| P03 | 29 | 40 | 137 | True |
| P04 | 29 | 40 | 138 | True |
| P05 | 29 | 40 | 144 | True |
| P06 | 29 | 40 | 142 | True |
| P07 | 29 | 40 | 138 | True |
| P08 | 28 | 40 | 172 | True |
| P09 | 27 | 40 | 165 | True |
| P10 | 31 | 40 | 187 | True |
| P11 | 31 | 40 | 185 | True |
| P12 | 31 | 40 | 201 | True |
| P13 | 32 | 40 | 224 | True |
| P14 | 29 | 40 | 197 | True |
| P15 | 29 | 40 | 199 | True |
| P16 | 32 | 40 | 242 | True |
| P17 | 29 | 40 | 204 | True |
| P18 | 29 | 40 | 204 | True |
| P19 | 32 | 40 | 224 | True |
| P20 | 28 | 40 | 175 | True |
| P21 | 28 | 40 | 168 | True |
| P22 | 30 | 40 | 184 | True |
| P23 | 30 | 40 | 194 | True |
| P24 | 32 | 40 | 203 | True |
| P25 | 30 | 40 | 185 | True |
| P26 | 32 | 40 | 226 | True |
| P27 | 30 | 40 | 235 | True |
| P28 | 32 | 40 | 257 | True |
| P29 | 30 | 40 | 189 | True |
| P30 | 28 | 40 | 168 | True |
| P31 | 27 | 40 | 157 | True |
| P32 | 30 | 40 | 194 | True |
| P33 | 30 | 40 | 209 | True |
| P34 | 32 | 40 | 213 | True |
| P35 | 25 | 40 | 154 | True |
| P36 | 25 | 40 | 132 | True |
| P37 | 28 | 40 | 172 | True |
| P38 | 31 | 40 | 198 | True |
| P39 | 31 | 40 | 211 | True |
| P40 | 30 | 40 | 184 | True |
| P41 | 28 | 40 | 164 | True |
| P42 | 32 | 40 | 204 | True |

## 8. Checklist

Merge checks (no gold needed): 50 of 50 random sets of 5 schemes passed (seed 20261119). Checks: no duplicate keys; keys = include_in_checklist rows; required_by = schemes with a row for the key; level = strongest requirement_type across schemes.

Precision / recall against gold_checklists.csv: precision 0.8272 (82.7%), recall 0.9054 (90.5%) over 11 schemes ({'matched': 67, 'shown': 81, 'gold': 74}).

## 9. Latency (in-process requests; chat over HTTP to the running server)

**null** — skipped with --skip-latency.


## Not measured here

- Translation quality: human ratings in eval/translation_validation/ (separate sheets).
- Comparison with the live myScheme portal: by hand, not automated.

