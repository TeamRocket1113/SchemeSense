# Latency report

Date: 2026-11-19. Linux x86_64, Python 3.11.18 (inside the backend container). Startup (engine, catalog, graph): 2.27 s. Query embedding model ready: True. LLM provider: `none`.
Server-side, in-process requests (no network). p95 over all samples of an operation.

| Operation | n | p50 ms | p95 ms | max ms | Target p95 | Met |
|---|---|---|---|---|---|---|
| evaluate | 200 | 107.0 | 251.0 | 324.5 | < 300 ms | yes |
| household_evaluate_4 | 20 | 457.1 | 794.1 | 817.0 | < 1000 ms | yes |
| explain | 80 | 4.5 | 7.6 | 8.6 | none | – |
| what_if | 120 | 48.5 | 187.8 | 197.8 | none | – |
| what_if_suggestions | 60 | 209.7 | 318.8 | 397.9 | none | – |
| follow_up | 120 | 26.2 | 122.5 | 188.2 | none | – |
| search | 60 | 154.1 | 499.1 | 587.8 | < 500 ms | yes |
| graph_unlocks | 120 | 43.7 | 167.9 | 214.7 | none | – |
| chat_first_token | 25 | 30.4 | 150.6 | 160.5 | < 3000 ms | yes |

## Notes

- **what_if_suggestions**: docs/PLAN.md P11 aims for p95 < 1.5 s (re-runs the engine per candidate).
- **chat_first_token**: CLAUDE.md target applies when an LLM is configured.
- **chat_first_token**: time to the first `token` SSE event; p95 to the `final` event 154.3 ms.

## Per case

| Operation | Case | n | p50 ms | p95 ms |
|---|---|---|---|---|
| evaluate | tn_student | 40 | 145.8 | 314.0 |
| evaluate | household_farmer | 40 | 93.2 | 229.9 |
| evaluate | widow | 40 | 126.2 | 311.8 |
| evaluate | tn_student_no_income | 40 | 114.8 | 230.7 |
| evaluate | starting_business | 40 | 43.8 | 51.9 |
| household_evaluate_4 | 4 members, UP | 20 | 457.1 | 794.1 |
| explain | 62f086cf0d19ad9bf55aaf8a / tn_student | 40 | 3.8 | 4.7 |
| explain | 62ac1088144a74bd6d761ad7 / household_farmer | 40 | 6.2 | 7.9 |
| what_if | tn_student_high_income ['annual_family_income'] | 40 | 48.4 | 181.4 |
| what_if | tn_student ['education_level', 'marks_percentage'] | 40 | 38.2 | 140.5 |
| what_if | widow ['age'] | 40 | 52.3 | 195.1 |
| what_if_suggestions | tn_student_high_income | 20 | 243.6 | 318.8 |
| what_if_suggestions | household_farmer | 20 | 165.8 | 282.2 |
| what_if_suggestions | widow | 20 | 203.0 | 325.2 |
| follow_up | tn_student | 40 | 31.1 | 180.8 |
| follow_up | starting_college | 40 | 22.7 | 114.5 |
| follow_up | farming | 40 | 26.9 | 119.7 |
| search | 30 queries x2, mode=hybrid | 60 | 154.1 | 499.1 |
| graph_unlocks | profile basis: tn_student | 40 | 46.6 | 156.3 |
| graph_unlocks | profile basis: household_farmer | 40 | 53.2 | 175.0 |
| graph_unlocks | 5 scheme_ids | 40 | 3.4 | 3.9 |
| chat_first_token | 5 questions over HTTP to http://localhost:8000, LLM_PROVIDER=none | 25 | 30.4 | 150.6 |
