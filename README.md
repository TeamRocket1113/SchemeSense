# SchemeSense

**Explainable eligibility and application readiness for Indian government schemes.**

SchemeSense helps a person in India find out which government schemes and scholarships they can
actually receive, **why** they do or do not qualify, **what would change** the outcome, and **what
to prepare** before applying. It adds an explainable decision layer on top of a public snapshot of
3,534 schemes (488 Central, 3,046 State/UT across 36 states and UTs).

It is designed to complement official portals such as myScheme, not to replace them. It is an
academic capstone project (B.Tech, Artificial Intelligence and Data Science) and is not affiliated
with, endorsed by, or operated by the Government of India, MeitY, NeGD or the myScheme portal.

---

## Features

| | Feature | What it does |
|---|---|---|
| C1 | **Explainable three-valued eligibility** | One profile is checked against every applicable scheme. Each condition is ✓ Pass, ✕ Fail or ? Unknown, with the requirement, your value, the original source sentence, its section, extraction confidence and verification status. A missing value is Unknown, never Pass. No percentage scores. |
| C2 | **What-if simulator and smart follow-up** | For failed conditions on changeable attributes, the value that would satisfy the rule is substituted and the engine re-run over all schemes ("If annual family income were at most ₹2,50,000, 4 schemes would no longer fail…"). Fixed attributes (age, category, state…) are labelled. The follow-up asks the one structured question that is unknown in the most still-open schemes. |
| C3 | **Evidence-grounded chat** | Answers are built from retrieved scheme passages. Every claim cites a passage, and a deterministic guard drops any claim whose quote is not verbatim in the passage or whose figures are not in it. If nothing survives: "This information is not available in the source." Action chips (open scheme, official page, apply, checklist, what-if) use database URLs only. Works without an LLM key. |
| C4 | **Application readiness checklist** | Documents from the chosen schemes merged by `checklist_key`, showing which schemes need each item and whether it is mandatory, conditional or optional, plus each scheme's application steps. Tick boxes only; nothing is uploaded. |
| C5 | **Multilingual (English, Hindi, Tamil)** | The whole UI and every server-rendered explanation in three languages. Cross-language search with a multilingual embedding model. Rules are never translated, figures are inserted after translation, and the official English text is always shown beside translated text. |
| E1 | **Household profiles** | Shared household attributes plus 1–8 members, each evaluated by the same engine, with per-member results, a schemes × members view, a merged household checklist and a household-level follow-up question. |
| E2 | **Scholarship combination check** | For two or more selected scholarships, "no other scholarship" clauses are quoted with their source sentence and official link. SchemeSense never decides the conflict. Benefit amounts are shown as ranges labelled "estimate", built only from stated amounts with matching frequency. |
| E3 | **Relationship graph** | Schemes ↔ documents ↔ conditions (NetworkX). It powers "getting this certificate unlocks N of your schemes", shows which profile attribute a document evidences, and draws a small interactive graph on the checklist page. |
| E4 | **Life-event entry points** | Shortcuts such as Starting college, Expecting a baby, Farming, Turning 60 and Lost job. They pre-fill profile fields and filters that stay visible and editable, and never change rules. |

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI["React + Vite + TS<br/>Tailwind, Framer Motion,<br/>TanStack Query, i18next, React Flow"]
    SS[("sessionStorage<br/>profile / household /<br/>checklist / language")]
    UI <--> SS
  end

  subgraph Backend["FastAPI backend (Python 3.11)"]
    API["/api routers<br/>(Pydantic v2, extra=forbid)"]
    ENG["Eligibility engine<br/>port of reference/engine.py<br/>trees loaded once, immutable"]
    WI["What-if and follow-up"]
    CK["Checklist and scheme detail"]
    SR["Hybrid search<br/>tsvector + pgvector, RRF"]
    CH["Chat: rules router,<br/>retrieval, claim guard,<br/>DB-only actions"]
    HH["Household and life events"]
    GR["Graph (NetworkX)<br/>and scholarship index"]
    I18N["i18n: templates, glossary,<br/>number guard, translation cache"]
    EMB["multilingual-e5-base<br/>(query embeddings, CPU)"]
    API --> ENG & WI & CK & SR & CH & HH & GR
    WI --> ENG
    HH --> ENG
    CH --> SR & ENG
    SR --> EMB
    API --> I18N
  end

  LLM["Optional LLM<br/>(anthropic | gemini |<br/>openai_compatible)"]
  BH["Optional Bhashini"]
  DB[("PostgreSQL 16 + pgvector<br/>schema schemesense<br/>11 data tables, embeddings,<br/>translations cache")]

  UI -- "POST JSON (profile only in body)" --> API
  CH -. "phrase / draft cited claims" .-> LLM
  I18N -. "translate on demand" .-> BH
  I18N -. fallback .-> LLM
  ENG & CK & SR & CH & GR & I18N --> DB
```

Decisions and numbers come only from deterministic code and database values. The optional LLM
may classify a question, reword an engine summary (figures held in placeholders), draft cited
claims that the guard then checks, and translate. It never decides eligibility and never
produces a URL.

```
backend/   FastAPI app (app/), Alembic migrations, tests/, eval/ (latency, retrieval, harness)
frontend/  React app (src/), locales en/hi/ta, Playwright e2e, audit scripts
db/        init SQL (CREATE EXTENSION vector) and notes
docs/      PLAN.md (architecture), decisions.md (ADR log)
SchemeSense_app_data/  read-only input: schema.sql, import.sql, CSVs, DATA_DICTIONARY.md, reference/engine.py
```

## Setup on Windows

Requirements: **Docker Desktop** (WSL 2 backend, at least 6 GB of memory for Docker) and
**Node.js 20+** (only for running the frontend tests outside Docker). The project path contains a
space, so always quote it.

1. Put the data in place. `SchemeSense_app_data\data\` (11 CSVs and `embedding_input.jsonl`) is not
   committed. Copy it into the project folder.
2. Create your `.env` from the template and change the database password:

```powershell
Set-Location "C:\Project SCHEMESENSE"
```

```powershell
Copy-Item .env.example .env
```

3. Build and start the database, backend (http://localhost:8000) and frontend (http://localhost:5173):

```powershell
docker compose up -d --build
```

   The backend runs `alembic upgrade head` on start. Revision 0001 executes
   `SchemeSense_app_data/schema.sql` as is, and 0002 creates the vector table with 768 dimensions.

### Seeding

Load the 11 CSVs (table order and column lists come from `import.sql`; one transaction):

```powershell
docker compose --profile seed run --rm seed
```

To reload from scratch (truncates the data tables and embeddings):

```powershell
docker compose --profile seed run --rm seed --reset
```

Restart the backend afterwards so it loads the condition trees:

```powershell
docker compose restart backend
```

Check: http://localhost:8000/api/health reports row counts and `engine_loaded: true`.

### Embedding job

Vector search needs one embedding per citable section (62,785 rows, `intfloat/multilingual-e5-base`,
768 dimensions, CPU). The first run downloads the model (~1.1 GB) into the `hf_cache` volume and
takes a long time on CPU. It is resumable: unchanged sections are skipped.

```powershell
docker compose exec backend python -m app.embed
```

```powershell
docker compose exec backend python -m app.embed --check
```

Until embeddings and the query model are ready, search runs keyword-only and says so
(`"mode": "keyword_only"`).

## Environment variables

All variables are listed in `.env.example`. Secrets go only in `.env`, which is git-ignored.

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `schemesense` | database container |
| `DB_HOST_PORT` | `5433` | host port for Postgres (5432 is often taken) |
| `DATABASE_URL` | compose service URL | backend connection (`postgresql+psycopg://…`) |
| `DATABASE_URL_READONLY` | empty | optional read-only role for request paths |
| `DATA_DIR` | `/data` | folder with `schema.sql`, `import.sql`, `data/*.csv` (mounted read-only) |
| `EMBEDDING_MODEL`, `EMBEDDING_DIM` | `intfloat/multilingual-e5-base`, `768` | embedding model |
| `HF_HOME` | `/hf_cache` | model cache (Docker volume) |
| `LLM_PROVIDER` | `none` | `none`, `anthropic`, `gemini` or `openai_compatible` |
| `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_TIMEOUT_S` | empty, `30` | LLM settings; on timeout the chat falls back to rule-based answers |
| `TRANSLATOR` | `auto` | `auto` (Bhashini if configured, else LLM, else none), `bhashini`, `llm`, `none` |
| `BHASHINI_USER_ID`, `BHASHINI_API_KEY`, `BHASHINI_PIPELINE_ID` | empty | Bhashini translation |
| `CORS_ORIGINS` | `http://localhost:5173` | allowed browser origins |
| `LOG_LEVEL` | `INFO` | backend log level (logs never contain profile values) |
| `BACKEND_HOST_PORT`, `FRONTEND_HOST_PORT` | `8000`, `5173` | host ports |
| `API_PROXY_TARGET` | `http://backend:8000` | where the Vite server proxies `/api` |
| `VITE_API_BASE` | empty | call the API directly instead of through the proxy |

Without an LLM key and translator, everything still works: the chat answers with verified
excerpts and the UI and explanations are fully translated from locale files. Only free scheme
text (passages, chat excerpts) stays in official English, with a note.

## Running tests

Backend (inside the container; needs the seeded database and the CSVs):

```powershell
docker compose exec backend python -m pytest
```

This includes:
- the parity test: 520 random profiles plus the scenario and edge-case profiles, checked against
  `reference/engine.py` for identical statuses and per-condition results
- AND/OR truth tables
- the 14 scenarios from CLAUDE.md section 4
- database, API, chat-guard and i18n tests

Data or database problems fail loudly instead of skipping. Latency benchmarks are marked `perf`
and run separately:

```powershell
docker compose exec backend python -m pytest -m perf -s tests/perf
```

Frontend (from `frontend\`; the e2e tests need the backend running):

```powershell
Set-Location "C:\Project SCHEMESENSE\frontend"; npm install
```

```powershell
npm run typecheck; npm run check:locales; npm run audit:disclaimers
```

```powershell
npx playwright install chromium; npm run test:e2e
```

### Reports and evaluation

The evaluation compares SchemeSense ("ours") with three baselines on human-filled gold files:
- **B1** filter-only: state/Central and individual filters, no condition logic
- **B2** LLM-only: the scheme's eligibility text and the profile, temperature 0
- **B3** the SchemeSense chat with its claim checker disabled

1. Fill the gold files in `backend/eval/gold/`; its README explains every column.
   `gold_condition_labels.csv` comes pre-filled with the conditions of 60 scholarship schemes,
   plus the 86 conditions of the 12 schemes used in `gold_profiles.csv`. Labelling those 86 lets
   the report separate engine accuracy from extraction errors (section 2b, below).
2. Run every system. Raw outputs go to a new `backend/eval/runs/<timestamp>/` that is never
   overwritten:

```powershell
docker compose exec backend python -m eval.run_systems
```

3. Compute the metrics for the latest run. This writes `results.json` (same structure as
   `backend/charts/results.json`), `metrics_full.json`, `REPORT.md` (every number with its sample
   size and the command that reproduces it) and `claims_to_label.csv`:

```powershell
docker compose exec backend python -m eval.metrics
```

4. Label `claims_to_label.csv`, save the labelled copy as `claims_labelled.csv` in the same run
   folder, and run step 3 again (add `--run eval/runs/<timestamp>`).

B2 and B3 run only when `LLM_PROVIDER` and a key are set in `.env`; otherwise they are reported as
"not run". Any metric whose gold file is empty is `null`, with the reason in `REPORT.md`. Some
metrics need neither gold data nor an LLM and are computed on every run:
- latency (200 runs after 20 warm-up)
- follow-up efficiency (smart vs fixed question order) on synthetic profiles
- checklist merge checks

Decision accuracy is reported end to end (what a user gets) and split by subsets fixed by the gold
files (REPORT.md section 2b): profiles fully expressible in SchemeSense vs profiles with extra facts,
and schemes whose extracted rules a person labelled all correct vs not. **Engine accuracy** is the
accuracy on rows with both verified rules and an expressible profile. It isolates the decision
logic and stays null until the gold-profile schemes' conditions are labelled. It is never a
replacement for the end-to-end number.

`eval.perf_report` is the shorter latency report used during hardening
(`backend/eval/reports/perf.md`).

## Decision rules

- **Three values.** Each condition is PASS, FAIL or UNKNOWN; a missing profile value is UNKNOWN.
  AND: any FAIL → FAIL, all PASS → PASS, otherwise UNKNOWN. OR: any PASS → PASS, all FAIL → FAIL,
  otherwise UNKNOWN. Non-mandatory members are shown but do not decide. Every applicable root
  group (selected by applicant type) must pass. A scheme with no mandatory extracted condition is
  Possibly eligible.
- **Display.** All mandatory conditions pass on a Verified scheme → "Eligible". On any other
  scheme → "Likely eligible — verification required". Any mandatory fail → "Not eligible", naming
  the failed conditions. Otherwise → "Possibly eligible", listing the unknown conditions. No scores.
- **Self-declarations** are answered per condition (Yes/No). Unanswered ones are UNKNOWN. They
  are never asked by the follow-up.
- **Applicant type.** Schemes for businesses, institutions, groups or government bodies are
  hidden from individuals by default; a labelled toggle shows them.
- **Profile.** `occupation`, `registration_status`, `existing_benefits` and `employment_status` are
  lists, where an empty list means "none" and a missing list means unknown. Annual and monthly
  incomes, and family and personal incomes, are separate attributes and are never converted into
  each other. Education uses the ordinal scale in the data dictionary.
- **What-if** results are informational only. They show how the rules work and are not advice to
  change or misstate any fact about yourself.
- **Links** come only from the database. The Apply button uses `schemes.apply_url` and only when
  it is set; otherwise "Official page". The LLM never produces a URL.
- **Deadlines** are not in the data. When the application text mentions a date, SchemeSense
  shows "Check the official page for dates" with the link.
- **Privacy.** Profiles and households live in the browser session. The server keeps no profile,
  logs no sensitive values and needs no account. No Aadhaar or document upload.

The interpretations behind these rules are recorded in `docs/decisions.md`.

## Limitations

- **All data is UNVERIFIED.** Every scheme and condition in the snapshot is unverified, so no
  result says "Eligible"; the best is "Likely eligible — verification required".
- **Rule extraction is automatic and rule-based.** Spot checks put condition precision at about
  80–86%. Some requirements are missed or mis-read, and about half the conditions are
  self-declarations that cannot be checked from a profile. Each row shows its source sentence and
  extraction confidence so a person can check it.
- **Deadlines are not provided.** `application_deadline` is always null; SchemeSense links to
  the official page instead.
- **Snapshot data.** No last-updated dates, no version history, and links were not re-checked.
  About a quarter of schemes state no rupee amount, and SchemeSense does not estimate one.
- **Only 1,265 schemes have a real application link;** the rest link to official or guideline pages.
- **Scheme-level only.** Each household member is checked separately; family-level rules not in
  the data are not captured. Scholarship conflicts are shown, never decided.
- **Machine translation** of scheme text is optional and has no quality claim until people rate it
  (`backend/eval/translation_validation/`). Hindi and Tamil retrieval is weaker than English on the
  small development set; see the evaluation report.
- **Card summaries use the engine's full failed and unknown lists**, including conditions inside
  an OR branch that another branch already satisfied. The condition tree on the scheme page shows
  which branch decided. Narrowing the card lists (PLAN.md D1) has not been decided yet.
- **Latency headroom is thin on a laptop.** On Docker Desktop for Windows, the evaluate endpoint's
  p95 (about 4 MB of JSON per result) varied between about 200 and 410 ms per profile across runs.
  The engine itself takes about 30–65 ms. See `backend/eval/reports/perf.md` and `docs/decisions.md`
  (ADR-009).
- **Two English search cases miss the top 5** (PM-KISAN, and a Chhattisgarh maternity scheme). Their
  tests fail on purpose and were not loosened (ADR-008).
- **Not yet measured.** Accuracy metrics need human gold labels. Until they exist, the evaluation
  report says "not yet measured", and SchemeSense makes no claim of being better or faster than any
  official portal.

## Credits

Developed by Nisha and Sai Vishal.
