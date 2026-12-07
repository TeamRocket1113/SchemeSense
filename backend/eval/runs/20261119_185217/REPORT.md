# SchemeSense evaluation — run 20261119_185217

Raw outputs: `eval/runs/20261119_185217`. Metrics computed 2026-11-19T19:12:02. Every number is computed from the files named below; **null** means it could not be computed, and the reason is given. Nothing is estimated.

## Reproduce

```powershell
docker compose exec backend python -m eval.run_systems
docker compose exec backend python -m eval.metrics --run eval/runs/20261119_185217
```

## Setup recorded for this run

- Seed: 20261119; Python 3.11.18; Linux x86_64
- Packages: fastapi 0.115.6, sqlalchemy 2.0.36, pydantic 2.10.3, orjson 3.10.12, torch 2.5.1+cpu, sentence-transformers 3.3.1, transformers 4.46.3, networkx 3.4.2, httpx 0.28.1
- Query embedding: intfloat/multilingual-e5-base (snapshot d128750597153bb5987e10b1c3493a34e5a4502a, state ready)
- App LLM (used by `ours` and `B3` chat): {'provider': 'gemini', 'model': 'gemini-3.1-flash-lite', 'available': True}
- Baseline LLM (B2): {'provider': 'gemini', 'model': 'gemini-3.1-flash-lite', 'reason_unavailable': None} — temperature 0
- Fake LLM (tests only): False
- Gold files (sha256): gold_condition_labels.csv=21701fcc253d, gold_profiles.csv=82ba940b08d9, gold_questions.csv=1f23a5d68f7a, gold_checklists.csv=486e2f3c75f5
- Gold counts: {'profiles': 42, 'profile_scheme_rows': 42, 'questions': 46}

> **Gold status warning.** 88 of 88 gold rows are marked 'DRAFT-unverified' in the reviewer column. Every number that uses them is provisional until the rows are checked against the official scheme pages.

Gold facts SchemeSense's profile cannot hold (treated as unknown by ours/B1/B3; given to B2 as text), with the number of profiles that carry each:

`occupation` (41), `year_of_study` (11), `school_type` (10), `study_mode` (9), `district` (7), `area_type` (7), `receiving_other_scholarship` (4), `first_pg_degree` (4), `institution_recognized` (4), `aicte_approved_institution` (4), `course` (3), `lateral_entry` (3), `highest_marks_class_10_in_school` (3), `institution_type` (3), `school_recognized_by_government` (3), `availing_similar_assistance` (3), `gate_or_gpat_qualified` (2), `notified_institution` (2), `third_sibling_availing` (2), `has_disability_certificate` (2), `ugc_recognized_institution` (2), `mother_is_widow` (2)

Systems: **ours** run; **B1** run; **B2** run; **B3** run

Definitions: {"B1": "ELIGIBLE iff scheme is in the profile's state or Central and is for individuals", "inputs": "ours, B1 and B3 receive the structured profile attributes only; B2 also receives the gold row's other facts (keys that are not profile attributes, and values outside the data vocabulary) as free text", "B2_decision_system_prompt": "You decide whether an applicant is eligible for an Indian government scheme, using only the scheme's eligibility text and the applicant profile given. A field missing from the profile is unknown. Reply with exactly one label: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL. Use CANNOT_TELL when the profile lacks information the text requires.", "B2_qa_system_prompt": "Answer the user's question about Indian government schemes in a few sentences. Do not include links.", "B2_temperature": 0, "B3": "chat pipeline with app.chat.guard.Guard replaced by an accept-all checker", "ours_decision_mapping": {"ELIGIBLE": "ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "ELIGIBLE", "POSSIBLY_ELIGIBLE": "CANNOT_TELL", "NOT_ELIGIBLE": "NOT_ELIGIBLE", "NOT_APPLICABLE": "NOT_ELIGIBLE"}}

## 1. Condition extraction (precision / recall / F1)

**null** — no scheme has every condition labelled in gold_is_correct_yes_no (0 started, 60 pre-filled).

## 2. Decision accuracy

Gold: gold_profiles.csv (one row per profile × scheme). Labels: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL.

| System | Accuracy | correct / n | errors | unparsed |
|---|---|---|---|---|
| ours | 0.5238 (52.4%) | 22 / 42 | 0 | 0 |
| B1 | 0.3095 (30.9%) | 13 / 42 | 0 | 0 |
| B2 | 0.9756 (97.6%) | 40 / 41 | 1 | 0 |
| B3 | 0.5238 (52.4%) | 22 / 42 | 0 | 0 |

ours by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.5122 (51.2%) | 21 / 41 |

ours by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.0000 (0.0%) | 0 / 12 |
| missing_info | 0.8000 (80.0%) | 4 / 5 |
| one_fail | 0.7200 (72.0%) | 18 / 25 |

ours by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.5238 (52.4%) | 22 / 42 |

B1 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.2927 (29.3%) | 12 / 41 |

B1 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 1.0000 (100.0%) | 12 / 12 |
| missing_info | 0.0000 (0.0%) | 0 / 5 |
| one_fail | 0.0400 (4.0%) | 1 / 25 |

B1 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.3095 (30.9%) | 13 / 42 |

B2 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.9750 (97.5%) | 39 / 40 |

B2 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.9167 (91.7%) | 11 / 12 |
| missing_info | 1.0000 (100.0%) | 5 / 5 |
| one_fail | 1.0000 (100.0%) | 24 / 24 |

B2 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.9756 (97.6%) | 40 / 41 |

B3 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.5122 (51.2%) | 21 / 41 |

B3 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.0000 (0.0%) | 0 / 12 |
| missing_info | 0.8000 (80.0%) | 4 / 5 |
| one_fail | 0.7200 (72.0%) | 18 / 25 |

B3 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.5238 (52.4%) | 22 / 42 |

## 3. Explanation faithfulness (ours)

0.6364 (63.6%): 14 of 22 explanations. for correctly decided NOT_ELIGIBLE / CANNOT_TELL rows, the explanation names exactly the gold failed / unknown conditions (by condition id, or by attribute when the gold lists attribute names).

## 4. Retrieval recall@k per language (ours, GET /api/search)

| Language | n | scheme recall@5 | scheme recall@10 | section recall@5 | section recall@10 | mode |
|---|---|---|---|---|---|---|
| en | 26 | 0.5769 (57.7%) | 0.6154 (61.5%) | 0.3462 (34.6%) | 0.3846 (38.5%) | hybrid |
| hi | 6 | 0.3333 (33.3%) | 0.3333 (33.3%) | 0.3333 (33.3%) | 0.3333 (33.3%) | hybrid |
| ta | 6 | 0.8333 (83.3%) | 0.8333 (83.3%) | 0.8333 (83.3%) | 0.8333 (83.3%) | hybrid |

scheme_recall@k: the gold section's scheme is among the top k schemes; section_recall@k: the gold section is among the sections shown for them.

## 5. Unsupported claims and citation coverage (human-labelled)

Claims exported: {'exported': 307, 'file': 'claims_to_label.csv', 'labels_read_from': 'claims_to_label.csv'}.

| System | Unsupported rate | n labelled | Citation coverage |
|---|---|---|---|
| ours | null: 91 claims exported to claims_to_label.csv; none labelled yet | – | null: 91 claims exported to claims_to_label.csv; none labelled yet |
| B2 | null: 121 claims exported to claims_to_label.csv; none labelled yet | – | null: B2 gives no citations |
| B3 | null: 95 claims exported to claims_to_label.csv; none labelled yet | – | null: 95 claims exported to claims_to_label.csv; none labelled yet |

Unsupported = label_supported 'no' / labelled claims ('partly' reported separately in metrics_full.json). Citation coverage = claims whose cited passage supports them (label_citation_supports 'yes') / labelled claims.

## 6. 'Not in the source' on unanswerable questions (ours)

0.3750 (37.5%): 3 of 8.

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
| smart unresolved (mean) | 598.48 | 524.36 | 449.4 | 319.45 | 307.43 | 307.19 | 307.19 |
| fixed unresolved (mean) | 598.48 | 512.83 | 512.83 | 512 | 464.69 | 464.69 | 307.19 |

| profile | smart questions until done | questionnaire length | final unresolved | same end state |
|---|---|---|---|---|
| P01 | 33 | 40 | 277 | True |
| P02 | 31 | 40 | 255 | True |
| P03 | 33 | 40 | 274 | True |
| P04 | 33 | 40 | 277 | True |
| P05 | 33 | 40 | 284 | True |
| P06 | 33 | 40 | 281 | True |
| P07 | 33 | 40 | 276 | True |
| P08 | 32 | 40 | 282 | True |
| P09 | 31 | 40 | 277 | True |
| P10 | 34 | 40 | 301 | True |
| P11 | 34 | 40 | 304 | True |
| P12 | 34 | 40 | 317 | True |
| P13 | 34 | 40 | 347 | True |
| P14 | 32 | 40 | 312 | True |
| P15 | 32 | 40 | 316 | True |
| P16 | 34 | 40 | 376 | True |
| P17 | 32 | 40 | 319 | True |
| P18 | 32 | 40 | 319 | True |
| P19 | 34 | 40 | 345 | True |
| P20 | 33 | 40 | 329 | True |
| P21 | 33 | 40 | 321 | True |
| P22 | 34 | 40 | 347 | True |
| P23 | 34 | 40 | 358 | True |
| P24 | 34 | 40 | 319 | True |
| P25 | 33 | 40 | 297 | True |
| P26 | 34 | 40 | 346 | True |
| P27 | 33 | 40 | 357 | True |
| P28 | 34 | 40 | 386 | True |
| P29 | 33 | 40 | 304 | True |
| P30 | 32 | 40 | 221 | True |
| P31 | 31 | 40 | 262 | True |
| P32 | 33 | 40 | 307 | True |
| P33 | 33 | 40 | 329 | True |
| P34 | 34 | 40 | 331 | True |
| P35 | 31 | 40 | 282 | True |
| P36 | 31 | 40 | 253 | True |
| P37 | 33 | 40 | 306 | True |
| P38 | 34 | 40 | 361 | True |
| P39 | 34 | 40 | 382 | True |
| P40 | 33 | 40 | 293 | True |
| P41 | 31 | 40 | 268 | True |
| P42 | 32 | 40 | 204 | True |

## 8. Checklist

Merge checks (no gold needed): 50 of 50 random sets of 5 schemes passed (seed 20261119). Checks: no duplicate keys; keys = include_in_checklist rows; required_by = schemes with a row for the key; level = strongest requirement_type across schemes.

Precision / recall against gold_checklists.csv: precision 0.6667 (66.7%), recall 0.7297 (73.0%) over 11 schemes ({'matched': 54, 'shown': 81, 'gold': 74}).

## 9. Latency (in-process requests; chat over HTTP to the running server)

| Operation | p50 ms | p95 ms | n (after warm-up) | warm-up | note |
|---|---|---|---|---|---|
| evaluate_profile | 277.7 | 566.2 | 200 | 20 |  |
| explain_scheme | 10.6 | 19.2 | 200 | 20 |  |
| what_if | 93.2 | 372.0 | 200 | 20 |  |
| hybrid_search | 327.0 | 817.2 | 200 | 20 |  |
| chat_first_token | 3150.0 | 8827.0 | 200 | 20 | HTTP stream to http://localhost:8000 |

Samples: latency_samples.json. Docker Desktop on Windows shows large run-to-run variance (docs/decisions.md ADR-009).

## Not measured here

- Translation quality: human ratings in eval/translation_validation/ (separate sheets).
- Comparison with the live myScheme portal: by hand, not automated.

