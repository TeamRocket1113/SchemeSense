# SchemeSense — architecture and build plan (Phase 0)

Status: **draft for approval**. No app code has been written. Section 4 lists decisions that need the authors' answer before the phase that depends on them.

Grounding: CLAUDE.md, `SchemeSense_app_data/{README.md, DATA_DICTIONARY.md, schema.sql, import.sql, schema_pgvector.sql, reference/engine.py}` and BUILD_PROMPT.md. Numbers quoted below were measured by running the reference engine against the shipped CSVs.

---

## 1. Repository layout

```
C:\Project SCHEMESENSE\
├─ CLAUDE.md                      spec (unchanged)
├─ BUILD_PROMPT.md                phase prompts (unchanged)
├─ README.md                      setup, architecture, rules, limitations, credits (Phase 12 final)
├─ docker-compose.yml             db + backend + frontend (dev); profile "seed" runs the seed job
├─ docker-compose.prod.yml        optional: built frontend served by backend/nginx (Phase 12)
├─ .env.example                   every variable, no secrets
├─ .gitignore                     SchemeSense_app_data/data/, .env, node_modules, __pycache__,
│                                 .pytest_cache, model caches (hf_cache/), dist/, playwright-report/
├─ docs/
│  ├─ PLAN.md                     this file
│  └─ decisions.md                answers to Section 4, kept as an ADR log
├─ SchemeSense_app_data/          READ-ONLY input (CSV, jsonl, schema, reference engine)
├─ db/
│  ├─ init/00_extensions.sql      CREATE EXTENSION vector (runs on first container start)
│  └─ README.md                   how migrations + seed relate to schema.sql / import.sql
├─ backend/
│  ├─ Dockerfile
│  ├─ pyproject.toml              fastapi, sqlalchemy 2, alembic, psycopg 3, pydantic 2, networkx,
│  │                              sentence-transformers (optional extra "embed"), pytest, httpx
│  ├─ alembic.ini
│  ├─ alembic/versions/
│  │  ├─ 0001_schema.py           executes SchemeSense_app_data/schema.sql read from disk (no retyping)
│  │  └─ 0002_pgvector.py         extension + scheme_embeddings with vector(768)
│  ├─ app/
│  │  ├─ main.py                  FastAPI app, routers, lifespan (loads engine/graph once)
│  │  ├─ config.py                pydantic-settings from .env
│  │  ├─ db.py                    engine/session; read-only role for request paths
│  │  ├─ models/                  SQLAlchemy models mirroring schema.sql column-for-column
│  │  ├─ seed.py                  python -m app.seed [--reset]  (COPY, import.sql order + column lists)
│  │  ├─ embed.py                 python -m app.embed  (resumable, hash-skipping)
│  │  ├─ logging.py               structured logs with a body/value redaction filter
│  │  ├─ vocab.py                 attribute vocabulary, labels, input types, FIXED_ATTRIBUTES, EDU_RANK
│  │  ├─ eligibility/
│  │  │  ├─ logic.py              AND/OR three-valued
│  │  │  ├─ loader.py             immutable condition trees from Postgres at startup
│  │  │  ├─ engine.py             port of reference/engine.py (same semantics)
│  │  │  ├─ explain.py            condition-tree view + deterministic formatter (₹ Indian grouping)
│  │  │  ├─ whatif.py             what_if, smallest_changes
│  │  │  └─ followup.py           follow-up ranking + question metadata
│  │  ├─ schemes/                 detail, listing, sources/links policy, deadline note
│  │  ├─ checklist/               merge by checklist_key, application steps
│  │  ├─ search/                  keyword (tsvector) + vector + RRF
│  │  ├─ chat/                    router, retrieval, llm/ (anthropic|gemini|openai_compatible|none),
│  │  │                           guard.py (quote-substring + number check), actions.py (DB-only URLs), sse.py
│  │  ├─ household/               merge(shared, member) -> Profile, evaluate, checklist, follow-up
│  │  ├─ life_events.py           declarative registry
│  │  ├─ scholarships/            scholarship set, conflict clauses, benefit estimates
│  │  ├─ graph/                   NetworkX build, doc<->attribute mapping table, unlocks, subgraph
│  │  ├─ i18n/                    translator (bhashini|llm|none), cache in `translations`, glossary.yaml,
│  │  │                           explanation templates en/hi/ta, number guard
│  │  ├─ api/                     routers + Pydantic schemas (one module per area, Section 2)
│  │  └─ disclaimers.py           the Section 8 texts, single source for API responses
│  ├─ tests/
│  │  ├─ unit/                    truth tables, operators, formatter, guard, merge
│  │  ├─ parity/                  500+ random profiles + scenario profiles vs reference engine
│  │  ├─ scenarios/               the 14 CLAUDE.md scenarios (API level)
│  │  ├─ db/                      model ⇄ live-DB column parity, row counts
│  │  └─ perf/                    p95 benchmarks (marked, run explicitly)
│  └─ eval/                       harness (Section 9): gold file templates, scripts, report writer
└─ frontend/
   ├─ Dockerfile, package.json, vite.config.ts, tailwind.config.ts, tsconfig.json
   ├─ public/locales/{en,hi,ta}/*.json      all UI strings, attribute + enum labels, disclaimers
   ├─ src/
   │  ├─ main.tsx, App.tsx, routes.tsx
   │  ├─ api/                    typed client (types generated from FastAPI OpenAPI)
   │  ├─ state/                  sessionStorage stores: profile, household, checklist, language, theme
   │  ├─ features/               landing, profile, results, scheme, whatif, checklist, graph,
   │  │                          household, scholarships, chat, about
   │  ├─ components/             StatusBadge (icon+text), ConditionRow, LogicGroup, Drawer, Sheet,
   │  │                          Skeleton, DisclaimerStrip, LanguageSwitcher, OfficialTextToggle
   │  ├─ motion/                 shared Framer variants, reduced-motion aware
   │  └─ styles/                 tokens (indigo/teal + marigold), light/dark
   └─ tests/e2e/                 Playwright smoke flows
```

`.env.example` (names only):
`DATABASE_URL`, `DATABASE_URL_READONLY`, `DATA_DIR=/data` (mounted read-only), `EMBEDDING_MODEL=intfloat/multilingual-e5-base`, `EMBEDDING_DIM=768`, `HF_HOME`, `LLM_PROVIDER=none|anthropic|gemini|openai_compatible`, `LLM_MODEL`, `LLM_API_KEY`, `LLM_BASE_URL`, `TRANSLATOR=none|bhashini|llm`, `BHASHINI_USER_ID`, `BHASHINI_API_KEY`, `BHASHINI_PIPELINE_ID`, `CORS_ORIGINS`, `LOG_LEVEL`, `VITE_API_BASE`.

Docker: `db` = `pgvector/pgvector:pg16` (named volume, healthcheck); `backend` (uvicorn --reload, mounts `./backend` and `./SchemeSense_app_data:/data:ro`, runs `alembic upgrade head` on start); `frontend` (Vite dev server); `seed` one-shot service under a compose profile.

---

## 2. API design

Conventions
- Prefix `/api`. JSON. **Any request carrying a profile or household is a POST body**: never a query string (privacy rule 19). The server stores nothing from these requests and the request-logging middleware logs method, path, status and latency only.
- Every Pydantic model uses `extra="forbid"`. Profiles are serialised with `exclude_unset=True` so a missing attribute stays missing (UNKNOWN), and explicit `null` is also treated as missing exactly as the reference does.
- Status enum (`EligibilityStatus`): `ELIGIBLE | LIKELY_ELIGIBLE_VERIFICATION_REQUIRED | POSSIBLY_ELIGIBLE | NOT_ELIGIBLE | NOT_APPLICABLE`. `Tri = PASS | FAIL | UNKNOWN`.
- `lang` (`en|hi|ta`) is accepted where text is returned; rules and numbers are never translated.
- Disclaimers are returned as fields (`disclaimers: {results, data, what_if, ...}`) from `disclaimers.py`, so the UI and API never drift.

### 2.1 Shared schemas

```python
class Profile(BaseModel):                       # all optional; vocabulary from DATA_DICTIONARY.md
    applicant_type: ApplicantType = "individual"  # individual|business|organisation|institution|group|government|community
    include_non_individual: bool = False
    declarations: dict[str, bool] = {}           # condition_id -> answer
    # numbers
    age: float | None; family_member_age: float | None
    annual_family_income: float | None; annual_income: float | None
    monthly_family_income: float | None; monthly_income: float | None
    marks_percentage: float | None; cgpa: float | None
    disability_percentage: float | None; residence_duration_years: float | None
    land_holding_area: float | None              # hectares (see D6)
    # booleans
    student_status, disability, bpl_status, owns_agricultural_land, minority_community,
    government_employee, receives_pension, pregnant_or_lactating, family_member_disability,
    income_tax_payer, orphan_status, family_member_government_employee,
    family_income_tax_payer, senior_citizen: bool | None
    # enums (scalar)
    state, domicile: StateName | None            # 36 states/UTs as spelled in schemes.state
    gender: Literal["female","male","transgender"] | None
    social_category: Literal["SC","ST","OBC","BC","DNT","GENERAL","EWS","EBC","MBC","SEBC"] | None
    citizenship: Literal["indian", ...] | None
    rural_or_urban: Literal["rural","urban"] | None
    marital_status: Literal["widowed","unmarried","deserted_or_separated","married","divorced"] | None
    religion: Literal["BUDDHIST","MUSLIM","CHRISTIAN","SIKH","JAIN","PARSI","ZOROASTRIAN", ...] | None
    education_level, current_course_level: EduLevel | None   # ordinal scale class_1 … postdoctoral
    institution_type: InstitutionType | None
    farmer_category: Literal["marginal","small", ...] | None
    # lists: [] = "none", absent = unknown
    occupation: list[Occupation] | None
    registration_status: list[Registration] | None
    existing_benefits: list[Literal["other_similar_scheme_benefit","other_scholarship","other_pension"]] | None
    employment_status: list[Literal["unemployed", ...]] | None

class Filters(BaseModel):
    state: str | None; categories: list[str] = []; level: Literal["Central","State/UT"] | None
    benefit_types: list[str] = []; restrict_to_state: bool = True   # reference default

class ConditionResult(BaseModel):
    condition_id: str; group_id: str
    attribute: str; attribute_label: str            # label from vocab (translated by lang)
    operator: str; requirement: Any; unit: str | None
    requirement_text: str                           # rendered from operator+value+unit, e.g. "at most ₹2,50,000"
    user_value: Any; user_value_text: str | None
    result: Tri; note: str | None                   # reference "why" text
    is_mandatory: bool; is_exclusion: bool; evaluation_mode: Literal["profile_attribute","self_declaration"]
    original_source_sentence: str; source_section_id: str | None
    extraction_confidence: float; verification_status: str
    line: str                                       # "Annual family income must be at most ₹2,50,000 — you entered ₹3,20,000 → ✕ Fail"

class SchemeCard(BaseModel):
    scheme_id: str; slug: str; scheme_name: str; state: str; level: str; categories: list[str]
    status: EligibilityStatus; display_label: str; verification_status: str
    no_rules_extracted: bool
    failed_conditions: list[ConditionResult]       # reference `failed` (parity)
    unknown_conditions: list[ConditionResult]      # reference `unknown` (parity)
    decisive_failed: list[ConditionResult]          # see D1 (pending approval)
    decisive_unknown: list[ConditionResult]
    counts: dict[str, int]                          # pass/fail/unknown, mandatory only
    apply_url: str | None; official_info_url: str | None
    deadline_note: str | None                       # "Check the official page for dates" iff application_text_mentions_date
    is_scholarship: bool
```

### 2.2 Endpoints by phase

| Phase | Method + path | Request | Response |
|---|---|---|---|
| 1 | `GET /api/health` | – | `{db: "ok"/"error", counts: {table: n}, engine_loaded, embeddings: {model, rows}, llm_provider, translator}` |
| 3 | `GET /api/meta/profile-schema` | `lang?` | `[{attribute, label, input_type, unit, allowed_values[{value,label}], is_list, is_fixed, is_sensitive, group}]` — drives the form, follow-up and what-if inputs |
| 3 | `POST /api/eligibility/evaluate` | `{profile, filters?, lang?}` | `{likely_eligible: SchemeCard[], possibly_eligible: SchemeCard[], not_eligible: SchemeCard[], not_applicable_count, totals, evaluated_count, disclaimers}`; sort: likely → possibly by fewest unknowns → not eligible by fewest failures |
| 3 | `POST /api/eligibility/explain/{scheme_id}` | `{profile, lang?}` | `{scheme: SchemeCard, roots: GroupNode[], self_declarations: ConditionResult[], disclaimers}` where `GroupNode = {group_id, operator, role, label_text ("All of"/"Any one of"/"Only applies if…"), group_label, is_mandatory, result, original_source_text, source_section_id, conditions: ConditionResult[], children: GroupNode[]}`. Self-declaration `question_text` = source sentence |
| 4 | `POST /api/eligibility/what-if` | `{profile, changes: {attribute: value}}` | `{changes_applied: [{attribute, from, to, is_fixed_attribute}], scheme_changes: [{scheme_id, scheme_name, before, after, flipped_conditions: [{condition_id, before, after, line}]}], summary: {no_longer_failing, newly_failing, by_status}, disclaimer}` |
| 4 | `POST /api/eligibility/what-if/suggestions` | `{profile}` | `{changeable: Suggestion[], fixed: Suggestion[], disclaimer}`; `Suggestion = {attribute, label, value, value_text, schemes_no_longer_failing, to_likely, to_possibly, sentence}` — each re-run through the engine |
| 4 | `POST /api/eligibility/follow-up` | `{profile, skipped?: [attr], lang?}` | `{question: {attribute, label, question_text, input_type, unit, allowed_values, resolves_count} \| null, ranking: [{attribute, count}] (top 5), done: bool}` |
| 5 | `GET /api/schemes` | `q, state, level, category, applicant_class, scholarship_only, page, page_size` | `{items: SchemeSummary[], total, page}` |
| 5 | `GET /api/schemes/{id_or_slug}` | `lang?` | `{overview, benefits: Benefit[], eligibility_sections, application: {by_mode: {online, offline, unspecified: Step[]}}, documents: Doc[], faqs, sources: {official[], application[], guidelines[], other[]}, links: {apply_url?, official_info_url}, deadline_note, verification_badge, sections: Section[]}`; every section addressable at `/schemes/{slug}#{section_id}`. Cached (ETag) |
| 5 | `GET /api/sections/{section_id}` | `lang?` | `{section_id, scheme_id, slug, section_type, title, cleaned_text, translation?: {lang, text, quality_status}}` |
| 5 | `POST /api/checklist` | `{scheme_ids[], lang?}` | `{items: [{checklist_key, display_name, requirement_level ("mandatory"/"conditional"/"optional" = strongest across schemes), required_by: [{scheme_id, scheme_name, requirement_type, applicable_condition, document_name, source_section_id}], alternatives[], satisfies_with_any_one, example_wording}], steps: [{scheme_id, scheme_name, by_mode}], disclaimers}`; mandatory → conditional → optional; no duplicate keys |
| 5 | `GET /api/categories`, `GET /api/states` | – | `[{value, display, count}]` |
| 6 | `GET /api/search` | `q, lang, state, level, category, k` (no profile) | `{mode: "hybrid"/"keyword_only", items: [{scheme_id, slug, scheme_name, score, sections: [{section_id, section_type, snippet_html}]}], latency_ms}` |
| 7 | `POST /api/chat` (SSE) | `{messages: [{role, content}], profile?, language, context?: {scheme_id?, page?}}` | events `token`, `final`: `{answer_markdown, citations: [{n, section_id, scheme_id, scheme_name, section_type, quote}], actions: Action[] (≤4), not_in_source, intent, guard: {claims_total, claims_dropped}}` |
| 8 | `POST /api/household/evaluate` | `{household, filters?, lang?}` | `{members: [{member_id, label, results: <evaluate response>}], combined: [{scheme_id, scheme_name, members: [{member_id, status}]}], follow_up: {attribute, level: "shared"/"member", member_id?, count, question}, disclaimers}` |
| 8 | `POST /api/household/checklist` | `{selections: [{member_id, scheme_id}]}` | same as checklist, `required_by` items carry `member_id` |
| 8 | `GET /api/life-events` | `lang?` | `[{id, title, icon, description, prefill, prompts, filters}]` |
| 8 | `POST /api/life-events/{id}/apply` | `{profile}` | `{proposed_profile, changed_fields: [{attribute, from, to}], prompts, filters}` — proposes only; never evaluates |
| 9 | `POST /api/scholarships/combination` | `{scheme_ids[]}` | `{scholarship_ids[], non_scholarship_ids[], warnings: [{scheme_with_clause, other_schemes, clause_type, clause_text, condition_id, source_section_id, official_info_url}], estimates: [{scheme_id, ranges: [{benefit_type, frequency, min, max, label: "estimate", source_sentence, section_id}], not_stated: bool}], combined: [{frequency, min, max, label: "Estimated combined range (derived)", scheme_ids}], disclaimer}` |
| 9 | `POST /api/graph/unlocks` | `{scheme_ids?} \| {profile}` | `{basis: "scheme_ids"/"profile_likely_possibly", items: [{checklist_key, display_name, unlocks_count, schemes[], evidences: [{attribute, conditions_count}]}]}` |
| 9 | `POST /api/graph/subgraph` | `{scheme_ids[]}` | `{nodes: [{id, type: scheme/document/attribute, label}], edges: [{source, target, kind, requirement_type?}], truncated}` (≤150 nodes) |
| 11 | `POST /api/translate/sections` | `{section_ids[], target_language}` | `[{section_id, translated_text \| null, english_text, engine, quality_status, rejected_reason?}]` (number guard) |

`Action` (chat, generated by code only):
`open_scheme{slug, section_id?}` · `open_official{url, label}` (from `schemes.official_info_url` or `scheme_sources`) · `apply{url}` (only `schemes.apply_url`) · `view_eligibility{scheme_id}` · `add_to_checklist{scheme_id}` · `open_checklist` · `run_what_if{attribute, value}` · `answer_follow_up{attribute}` · `search{query, filters}`. Any URL is looked up by id in the DB at response time; LLM output is never parsed for URLs.

`Household = {shared: {state, domicile, annual_family_income, monthly_family_income, bpl_status, rural_or_urban, minority_community, religion, social_category}, members: list[Member] (1–8)}`; `Member = {member_id, label, relation, overrides: Profile-subset incl. social_category, declarations}`. `merge(shared, member)`: member value wins; missing stays missing.

---

## 3. Frontend route and screen map

| Route | Screen | Notes |
|---|---|---|
| `/` | Landing | value proposition; CTAs "Check my eligibility" / "Check for my household"; life-event cards; disclaimer strip |
| `/start/:eventId` | Life-event confirmation | shows proposed fields (editable), then → `/profile` |
| `/profile` | Profile builder | core form + Smart follow-up card ("This resolves N schemes"); applicant-type selector; privacy note; sessionStorage |
| `/results` | Results | three groups with counts; filters (category, level, benefit type), in-results search; cards with one-line "why"; Apply / Official page / Add to checklist; "Show non-individual schemes" toggle; **what-if drawer** (overlay, `?whatif=1`) |
| `/schemes` | Browse & search | hybrid search, filters (no profile needed) |
| `/schemes/:slug` | Scheme detail | tabs `?tab=overview\|eligibility\|benefits\|apply\|documents\|faqs\|sources`; `#section_id` deep links; eligibility breakdown is the hero (AND/OR groups, inline Yes/No for self-declarations, source sentence + confidence + verification badge); what-if drawer |
| `/checklist` | Readiness checklist | merged items, tick boxes, needed-by chips, progress ring, steps per scheme, "unlocks N schemes", React Flow graph, print; scholarship combination panel when ≥2 scholarships tracked |
| `/household` | Household builder | shared card + up to 8 member cards |
| `/household/results` | Household results | per-member tabs, schemes × members matrix, household follow-up |
| `/household/checklist` | Household checklist | member + scheme chips, scholarship panel |
| `/about` | About & disclaimers | how decisions are made, data limits, verification levels, privacy, credits |
| `*` | Not found | |
| global | Chat sheet | floating button on every page; citations open `/schemes/:slug#section_id`; actions as buttons |
| global | Header/footer | language switcher, theme toggle, footer disclaimer + "Developed by Nisha and Sai Vishal" |

No route or query parameter ever carries profile values.

---

## 4. Risks, ambiguities and proposed interpretations

**Items marked ⚠ change business logic or what users are told; I will not proceed on them without your answer.** The rest are proposals I will follow unless you object.

### Needs your decision

**D1 ⚠ Which conditions to name in "Not eligible because…" / "Needs…".** The reference's `failed` and `unknown` lists are flat: every mandatory FAIL/UNKNOWN anywhere in the tree, including inside OR branches another branch already satisfied. Measured on a 21-year-old TN student profile: 3 schemes are *Likely eligible* yet have a non-empty `failed` list. Showing those as "Fails: …" is wrong.
*Proposal:* keep the reference lists unchanged (parity-tested), and add `decisive_failed` / `decisive_unknown`, computed by walking the tree: from a FAIL group, descend into its mandatory FAIL children (AND: those that failed; OR: all of them); from an UNKNOWN group, descend into UNKNOWN children only. Cards and summaries use the decisive lists; the full breakdown still shows every row.

**D2 ⚠ What-if suggestion scope.** The reference `smallest_changes` only proposes thresholds for numeric `≤`, `≥` and `<` (using `limit − 1` for `<`). Rule 8 also names "education level". It also proposes fixed attributes such as age (flagged).
*Proposal:* (a) port the reference exactly; (b) additionally propose ordinal `education_level ≥ X` (value = X); (c) do not auto-suggest `>` thresholds or boolean/enum flips — the user can still try any value in the free what-if; (d) fixed-attribute suggestions are returned in a separate `fixed` list labelled "shown only to explain the rule". Parity tests cover (a) only; (b) gets its own tests.

**D3 ⚠ Follow-up: attributes already answered.** The reference ranks attributes UNKNOWN in POSSIBLY_ELIGIBLE schemes even if the profile already has a value (e.g. land in an unconvertible unit, a value off the ordinal scale), which would re-ask the same question forever. No such case occurred in my sample, but it is possible.
*Proposal:* same counting as the reference, then exclude attributes present in the profile and attributes the user chose to skip ("Prefer not to say"); ties broken by booleans/enums first, then by name.

**D4 ⚠ Results without a state.** The reference restricts to `state + Pan India` only when the profile has `state`; with no state it evaluates all 3,534 schemes, so other states' schemes appear as "Possibly eligible".
*Proposal:* the UI requires state before showing results (API still accepts a profile without it, for parity). `domicile` is **not** copied from `state`; the form shows an unticked checkbox "My domicile is also <state>" that the user ticks themselves.

**D5 ⚠ `senior_citizen` vs `age`.** They are separate attributes (8 conditions use `senior_citizen`). Rule 7 forbids converting income variants; nothing says whether age implies senior_citizen.
*Proposal:* never derive it in the engine. The "Turning 60" life event and the form propose `senior_citizen = true` when age ≥ 60, shown as an editable proposed change.

**D6 Land area units.** The reference converts the *requirement* to hectares and compares it with the profile value, so the profile value must be in hectares. *Proposal:* the form asks area + unit (hectare or acre only) and converts acre → hectare with the reference factor 0.404686 before sending; local units (bigha, guntha) are not offered.

**D7 ⚠ What-if wording.** Rule 8's example says "4 more schemes would apply". The reference counts schemes that leave NOT_ELIGIBLE, most of which become *Possibly eligible*, not eligible.
*Proposal:* "If annual family income were at most ₹2,50,000, 4 schemes would no longer fail (1 likely eligible, 3 possibly eligible)."

**D8 ⚠ E2 conflict sources.** Rule 16 says `existing_benefits not_in` (e.g. `other_scholarship`). Values present: `other_scholarship`, `other_similar_scheme_benefit`, `other_pension`.
*Proposal:* include `other_scholarship` and `other_similar_scheme_benefit`; exclude `other_pension`. Plus the sentence regex from BUILD_PROMPT phase 9.

**D9 ⚠ E2 estimates and implausible amounts.** Some benefit rows carry `scheme_outlay_or_implausible_amount_not_a_per_beneficiary_benefit`.
*Proposal:* exclude those rows from estimate ranges and show them as "Scheme outlay, not a per-person amount". Ranges never mix frequencies or fill missing values; a combined range is shown only per identical frequency and only when no conflict warning involves those schemes.

**D10 ⚠ Applicant type.** Rule 6 only mentions a toggle. Reference semantics: an individual with `include_non_individual` evaluates individual/unspecified roots of business schemes (usually NOT_APPLICABLE); a non-individual `applicant_type` evaluates that type's roots.
*Proposal:* two controls: an "Applying as" selector (default individual; the "Starting a business" life event proposes `business`) and, for individuals, the labelled "Show schemes for businesses/organisations" toggle.

### Proposals I will follow unless you object

- **P1 Display labels.** `POSSIBLY_ELIGIBLE` with `no_rules_extracted = true` shows "Possibly eligible — no rules could be extracted; check the official page". `NOT_APPLICABLE` is a count only. `ELIGIBLE` cannot occur today because every scheme is UNVERIFIED; the code path exists and is tested with a fixture, never by editing data.
- **P2 Household follow-up** counts (member, scheme) pairs that are POSSIBLY_ELIGIBLE; a shared attribute is asked once at household level, a member attribute names the member.
- **P3 Chat number guard.** A number in a claim matches the passage after removing `₹`, commas and spaces (`₹2,50,000` = `250000`); words like "lakh"/"crore" must appear with the same figure. For Hindi/Tamil the guard runs on the English draft and numbers are re-inserted after translation; translations failing the number guard fall back to English.
- **P4 List-valued `employment_status`.** Treated like `occupation` (list; `[]` = none), as rule 18 writes `[unemployed]`.
- **P5 Schema load in Alembic.** `schema.sql` has its own `BEGIN/COMMIT`; revision 0001 reads the file and executes it on a raw autocommit connection, so the file stays untouched. `schema_pgvector.sql` hardcodes `vector(1024)`; revision 0002 applies the same DDL with 768 (file not edited).
- **P6 Self-declarations** (13,144 conditions, 11,018 `other_special_conditions`) appear only in the breakdown as Yes/No; never in the follow-up (rule 9 says structured only).
- **P7 Data quirks.** `value_type` also has `text`/`text_list` (1,870 rows, all self-declarations, so no engine impact). The data README refers to `backend/engine.py` and to IMPORT_INSTRUCTIONS.md / MULTILINGUAL_READINESS.md, which are not in this folder; I use `reference/engine.py`.
- **P8 Tests need the gitignored CSVs.** Parity and seed tests read `SchemeSense_app_data/data`; if it is absent they **fail with a clear message** rather than skip silently.
- **P9 Gold data.** The evaluation needs 30–50 gold profiles "from the verified subset", but no scheme is verified. The authors must verify a subset by hand (recorded in `verification_events`); until then every metric shows "not yet measured".
- **P10 Hosting.** `multilingual-e5-base` needs about 1.1 GB RAM and 62,785 × 768 vectors take about 200 MB plus the HNSW index, which exceeds most free tiers. Plan: embed locally, ship a DB dump, host the backend on a ≥2 GB instance; if only a small free tier is available, query embedding can be switched off and search degrades to keyword-only, reported honestly.
- **P11 Performance.** The reference took 0.18 s for one profile (722 schemes after the TN filter) using pandas rows; the port precompiles trees, so p95 < 300 ms looks achievable. Suggestions re-run the engine up to 9 times; no CLAUDE.md target exists, I will aim for p95 < 1.5 s and report it.

---

## 5. Phase map (one per session)

| # | Phase | Main deliverables | Done when |
|---|---|---|---|
| 1 | Infra, DB, seed | compose, Alembic 0001/0002, models, seed, `/health` | row counts match; model ⇄ DB test passes |
| 2 | Engine port | `eligibility/` + truth tables, operator tests, parity (500+), benchmark | parity identical; p95 < 300 ms |
| 3 | Eligibility API | evaluate, explain, formatter, profile-schema | scenarios 1, 2, 3, 8 |
| 4 | What-if, follow-up | 3 endpoints, efficiency simulation | scenarios 4, 5 |
| 5 | Detail, checklist | schemes, sections, checklist, filters | scenario 6, link + deadline tests |
| 6 | Hybrid search | embed job, search, RRF | scenario 10, recall@5 per language reported |
| 7 | Chat | SSE chat, guard, actions, no-LLM fallback | scenario 7, URL-injection test |
| 8 | Household, life events | merge, evaluate, checklist, registry | scenarios 11, 14; 4-member p95 < 1 s |
| 9 | Scholarships, graph | combination check, unlocks, subgraph | scenarios 12, 13 |
| 10 | Frontend | all screens, Playwright smoke | flows pass; Lighthouse ≥ 90 |
| 11 | Multilingual | locales, translator, cache, glossary, number guard | hi/ta screens complete; no quality claims |
| 12 | Hardening | perf report, full suite, eval harness, README | all targets reported honestly |
