# SchemeSense evaluation — run 20261120_052538

Raw outputs: `eval/runs/20261120_052538`. Metrics computed 2026-11-20T05:44:06. Every number is computed from the files named below; **null** means it could not be computed, and the reason is given. Nothing is estimated.

## Reproduce

```powershell
docker compose exec backend python -m eval.run_systems
docker compose exec backend python -m eval.metrics --run eval/runs/20261120_052538
```

## Setup recorded for this run

- Seed: 20261119; Python 3.11.18; Linux x86_64
- Packages: fastapi 0.115.6, sqlalchemy 2.0.36, pydantic 2.10.3, orjson 3.10.12, torch 2.5.1+cpu, sentence-transformers 3.3.1, transformers 4.46.3, networkx 3.4.2, httpx 0.28.1
- Query embedding: intfloat/multilingual-e5-base (snapshot d128750597153bb5987e10b1c3493a34e5a4502a, state ready)
- App LLM (used by `ours` and `B3` chat): {'provider': 'gemini', 'model': 'gemini-3.1-flash-lite', 'available': True}
- Baseline LLM (B2): {'provider': 'gemini', 'model': 'gemini-3.1-flash-lite', 'reason_unavailable': None} — temperature 0
- Fake LLM (tests only): False
- Gold files (sha256): gold_condition_labels.csv=21701fcc253d, gold_profiles.csv=9769a1d6ec69, gold_questions.csv=1f23a5d68f7a, gold_checklists.csv=d9e623978811
- Gold counts: {'profiles': 42, 'profile_scheme_rows': 42, 'questions': 46}

> **Gold status warning.** 88 of 88 gold rows are marked 'DRAFT-unverified' in the reviewer column. Every number that uses them is provisional until the rows are checked against the official scheme pages.

Gold facts SchemeSense's profile cannot hold (treated as unknown by ours/B1/B3; given to B2 as text), with the number of profiles that carry each:

`institution_type` (19), `year_of_study` (11), `study_mode` (9), `district` (7), `first_pg_degree` (4), `institution_recognized` (4), `course` (3), `lateral_entry` (3), `school_type` (3), `highest_marks_class_10_in_school` (3), `gate_or_gpat_qualified` (2), `notified_institution` (2), `third_sibling_availing` (2), `has_disability_certificate` (2), `mother_is_widow` (2)

Systems: **ours** run; **B1** run; **B2** run; **B3** run

Definitions: {"B1": "ELIGIBLE iff scheme is in the profile's state or Central and is for individuals", "inputs": "ours, B1 and B3 receive the structured profile attributes only; B2 also receives the gold row's other facts (keys that are not profile attributes, and values outside the data vocabulary) as free text", "B2_decision_system_prompt": "You decide whether an applicant is eligible for an Indian government scheme, using only the scheme's eligibility text and the applicant profile given. A field missing from the profile is unknown. Reply with exactly one label: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL. Use CANNOT_TELL when the profile lacks information the text requires.", "B2_qa_system_prompt": "Answer the user's question about Indian government schemes in a few sentences. Do not include links.", "B2_temperature": 0, "B3": "chat pipeline with app.chat.guard.Guard replaced by an accept-all checker", "ours_decision_mapping": {"ELIGIBLE": "ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "ELIGIBLE", "POSSIBLY_ELIGIBLE": "CANNOT_TELL", "NOT_ELIGIBLE": "NOT_ELIGIBLE", "NOT_APPLICABLE": "NOT_ELIGIBLE"}}

## 1. Condition extraction (precision / recall / F1)

**null** — no scheme has every condition labelled in gold_is_correct_yes_no (0 started, 60 pre-filled).

## 2. Decision accuracy

Gold: gold_profiles.csv (one row per profile × scheme). Labels: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL.

| System | Accuracy | correct / n | errors | unparsed |
|---|---|---|---|---|
| ours | 0.7143 (71.4%) | 30 / 42 | 0 | 0 |
| B1 | 0.2857 (28.6%) | 12 / 42 | 0 | 0 |
| B2 | 0.9268 (92.7%) | 38 / 41 | 1 | 0 |
| B3 | 0.7143 (71.4%) | 30 / 42 | 0 | 0 |

ours by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.7073 (70.7%) | 29 / 41 |

ours by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.2500 (25.0%) | 3 / 12 |
| missing_info | 0.8000 (80.0%) | 4 / 5 |
| one_fail | 0.9200 (92.0%) | 23 / 25 |

ours by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.7143 (71.4%) | 30 / 42 |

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

B2 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.9250 (92.5%) | 37 / 40 |

B2 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.8333 (83.3%) | 10 / 12 |
| missing_info | 1.0000 (100.0%) | 4 / 4 |
| one_fail | 0.9600 (96.0%) | 24 / 25 |

B2 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.9268 (92.7%) | 38 / 41 |

B3 by state:

| state | accuracy | correct / n |
|---|---|---|
| Kerala | 1.0000 (100.0%) | 1 / 1 |
| Tamil Nadu | 0.7073 (70.7%) | 29 / 41 |

B3 by profile type:

| profile type | accuracy | correct / n |
|---|---|---|
| all_pass | 0.2500 (25.0%) | 3 / 12 |
| missing_info | 0.8000 (80.0%) | 4 / 5 |
| one_fail | 0.9200 (92.0%) | 23 / 25 |

B3 by language:

| language | accuracy | correct / n |
|---|---|---|
| en | 0.7143 (71.4%) | 30 / 42 |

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

Claims exported: {'exported': 291, 'file': 'claims_to_label.csv', 'labels_read_from': 'claims_to_label.csv'}.

| System | Unsupported rate | n labelled | Citation coverage |
|---|---|---|---|
| ours | null: 110 claims exported to claims_to_label.csv; none labelled yet | – | null: 110 claims exported to claims_to_label.csv; none labelled yet |
| B2 | null: 56 claims exported to claims_to_label.csv; none labelled yet | – | null: B2 gives no citations |
| B3 | null: 125 claims exported to claims_to_label.csv; none labelled yet | – | null: 125 claims exported to claims_to_label.csv; none labelled yet |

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
| smart unresolved (mean) | 598.48 | 429.71 | 318.36 | 206.71 | 196.19 | 196.19 | 195.98 |
| fixed unresolved (mean) | 598.48 | 512.83 | 512.83 | 512 | 464.69 | 464.69 | 195.98 |

| profile | smart questions until done | questionnaire length | final unresolved | same end state |
|---|---|---|---|---|
| P01 | 30 | 40 | 168 | True |
| P02 | 27 | 40 | 150 | True |
| P03 | 30 | 40 | 165 | True |
| P04 | 30 | 40 | 167 | True |
| P05 | 30 | 40 | 173 | True |
| P06 | 30 | 40 | 172 | True |
| P07 | 30 | 40 | 167 | True |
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
| P20 | 30 | 40 | 210 | True |
| P21 | 30 | 40 | 203 | True |
| P22 | 32 | 40 | 224 | True |
| P23 | 32 | 40 | 234 | True |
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
| P35 | 27 | 40 | 173 | True |
| P36 | 27 | 40 | 149 | True |
| P37 | 30 | 40 | 193 | True |
| P38 | 32 | 40 | 237 | True |
| P39 | 32 | 40 | 254 | True |
| P40 | 30 | 40 | 184 | True |
| P41 | 28 | 40 | 164 | True |
| P42 | 32 | 40 | 204 | True |

## 8. Checklist

Merge checks (no gold needed): 50 of 50 random sets of 5 schemes passed (seed 20261119). Checks: no duplicate keys; keys = include_in_checklist rows; required_by = schemes with a row for the key; level = strongest requirement_type across schemes.

Precision / recall against gold_checklists.csv: precision 0.8272 (82.7%), recall 0.9054 (90.5%) over 11 schemes ({'matched': 67, 'shown': 81, 'gold': 74}).

## 9. Latency (in-process requests; chat over HTTP to the running server)

| Operation | p50 ms | p95 ms | n (after warm-up) | warm-up | note |
|---|---|---|---|---|---|
| evaluate_profile | 169.1 | 368.6 | 200 | 20 |  |
| explain_scheme | 4.9 | 7.3 | 200 | 20 |  |
| what_if | 59.6 | 252.7 | 200 | 20 |  |
| hybrid_search | 144.1 | 400.7 | 200 | 20 |  |
| chat_first_token | 2359.6 | 16082.2 | 200 | 20 | HTTP stream to http://localhost:8000 |

Samples: latency_samples.json. Docker Desktop on Windows shows large run-to-run variance (docs/decisions.md ADR-009).

## Not measured here

- Translation quality: human ratings in eval/translation_validation/ (separate sheets).
- Comparison with the live myScheme portal: by hand, not automated.

