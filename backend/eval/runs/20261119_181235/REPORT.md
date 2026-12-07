# SchemeSense evaluation — run 20261119_181235

Raw outputs: `/app/eval/runs/20261119_181235`. Metrics computed 2026-11-19T18:12:50. Every number is computed from the files named below; **null** means it could not be computed, and the reason is given. Nothing is estimated.

## Reproduce

```powershell
docker compose exec backend python -m eval.run_systems
docker compose exec backend python -m eval.metrics --run /app/eval/runs/20261119_181235
```

## Setup recorded for this run

- Seed: 20261119; Python 3.11.18; Linux x86_64
- Packages: fastapi 0.115.6, sqlalchemy 2.0.36, pydantic 2.10.3, orjson 3.10.12, torch 2.5.1+cpu, sentence-transformers 3.3.1, transformers 4.46.3, networkx 3.4.2, httpx 0.28.1
- Query embedding: intfloat/multilingual-e5-base (snapshot d128750597153bb5987e10b1c3493a34e5a4502a, state ready)
- App LLM (used by `ours` and `B3` chat): {'provider': 'none', 'model': None, 'available': False}
- Baseline LLM (B2): {'provider': 'none', 'model': None, 'reason_unavailable': 'LLM_PROVIDER is none (no key configured)'} — temperature 0
- Fake LLM (tests only): False
- Gold files (sha256): gold_condition_labels.csv=21701fcc253d, gold_profiles.csv=350c320e2fdf, gold_questions.csv=9d615390e9fb, gold_checklists.csv=7eb53510be9e
- Gold counts: {'profiles': 0, 'profile_scheme_rows': 0, 'questions': 0}

Systems: **ours** not run; **B1** not run; **B2** not run: LLM_PROVIDER is none (no key configured); **B3** not run: LLM_PROVIDER is none (no key configured) (without an LLM the chat shows only verbatim excerpts, so disabling the checker changes nothing)

Definitions: {"B1": "ELIGIBLE iff scheme is in the profile's state or Central and is for individuals", "B2_decision_system_prompt": "You decide whether an applicant is eligible for an Indian government scheme, using only the scheme's eligibility text and the applicant profile given. A field missing from the profile is unknown. Reply with exactly one label: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL. Use CANNOT_TELL when the profile lacks information the text requires.", "B2_qa_system_prompt": "Answer the user's question about Indian government schemes in a few sentences. Do not include links.", "B2_temperature": 0, "B3": "chat pipeline with app.chat.guard.Guard replaced by an accept-all checker", "ours_decision_mapping": {"ELIGIBLE": "ELIGIBLE", "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED": "ELIGIBLE", "POSSIBLY_ELIGIBLE": "CANNOT_TELL", "NOT_ELIGIBLE": "NOT_ELIGIBLE", "NOT_APPLICABLE": "NOT_ELIGIBLE"}}

## 1. Condition extraction (precision / recall / F1)

**null** — no scheme has every condition labelled in gold_is_correct_yes_no (0 started, 60 pre-filled).

## 2. Decision accuracy

Gold: gold_profiles.csv (one row per profile × scheme). Labels: ELIGIBLE / NOT_ELIGIBLE / CANNOT_TELL.

| System | Accuracy | correct / n | errors | unparsed |
|---|---|---|---|---|
| ours | null | – | – | null: no gold profiles were run (gold_profiles.csv empty when eval.run_systems ran) |
| B1 | null | – | – | null: no gold profiles were run (gold_profiles.csv empty when eval.run_systems ran) |
| B2 | null | – | – | null: no gold profiles were run (gold_profiles.csv empty when eval.run_systems ran) |
| B3 | null | – | – | null: no gold profiles were run (gold_profiles.csv empty when eval.run_systems ran) |

## 3. Explanation faithfulness (ours)

**null** — no gold profiles were run (gold_profiles.csv empty when eval.run_systems ran).

## 4. Retrieval recall@k per language (ours, GET /api/search)

**null** — no gold question with gold_section_id was run.

## 5. Unsupported claims and citation coverage (human-labelled)

Claims exported: {'exported': 0}.

| System | Unsupported rate | n labelled | Citation coverage |
|---|---|---|---|
| ours | null: no chat answers with claims in this run (gold_questions.csv empty, or every answer was 'not in the source') | – | null: no chat answers with claims in this run (gold_questions.csv empty, or every answer was 'not in the source') |
| B2 | null: no chat answers with claims in this run (gold_questions.csv empty, or every answer was 'not in the source') | – | null: B2 gives no citations |
| B3 | null: no chat answers with claims in this run (gold_questions.csv empty, or every answer was 'not in the source') | – | null: no chat answers with claims in this run (gold_questions.csv empty, or every answer was 'not in the source') |

Unsupported = label_supported 'no' / labelled claims ('partly' reported separately in metrics_full.json). Citation coverage = claims whose cited passage supports them (label_citation_supports 'yes') / labelled claims.

## 6. 'Not in the source' on unanswerable questions (ours)

**null** — no gold question marked answerable = no was run.

## 7. Follow-up efficiency (smart vs fixed order)

results.json uses the **synthetic** profiles. mean number of POSSIBLY_ELIGIBLE (unresolved) schemes in the profile's state + Central after q questions (index q = 0..N); start profile = state only; an attribute the profile has no value for is skipped and still counts as a question. Fixed order = the profile form order (app.vocab.PROFILE_FIELDS).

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

gold: **null** — no gold profile with a state.

## 8. Checklist

Merge checks (no gold needed): 50 of 50 random sets of 5 schemes passed (seed 20261119). Checks: no duplicate keys; keys = include_in_checklist rows; required_by = schemes with a row for the key; level = strongest requirement_type across schemes.

Precision / recall against gold_checklists.csv: **null** — gold_checklists.csv has no rows.

## 9. Latency (in-process requests; chat over HTTP to the running server)

| Operation | p50 ms | p95 ms | n (after warm-up) | warm-up | note |
|---|---|---|---|---|---|
| evaluate_profile | 151.9 | 328.2 | 200 | 20 |  |
| explain_scheme | 7.1 | 9.3 | 200 | 20 |  |
| what_if | 51.1 | 202.4 | 200 | 20 |  |
| hybrid_search | 150.5 | 435.5 | 200 | 20 |  |
| chat_first_token | 36.3 | 252.6 | 200 | 20 | HTTP stream to http://localhost:8000 |

Samples: latency_samples.json. Docker Desktop on Windows shows large run-to-run variance (docs/decisions.md ADR-009).

## Not measured here

- Translation quality: human ratings in eval/translation_validation/ (separate sheets).
- Comparison with the live myScheme portal: by hand, not automated.

