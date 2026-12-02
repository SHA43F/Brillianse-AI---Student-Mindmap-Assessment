# Student Mindmap — assessment prototype

A small, runnable implementation of an evidence-backed student intelligence engine. It demonstrates validated assessment ingestion, persistent and correctable student state, selective rough-work analysis, and bounded, task-specific prompting. The accompanying assessment document distinguishes this implemented core from the approved broader architecture.

## Quick start (tested path: SQLite, offline)

Python 3.11–3.13. From this directory:

```sh
python -m venv .venv
# Linux/macOS
. .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
export DEMO_MODE=1
export AI_MODE=offline
export DATABASE_URL=sqlite:///mindmap.db
alembic upgrade head
uvicorn mindmap.api:app --host 127.0.0.1 --port 8000
```

PowerShell equivalent: `$env:DEMO_MODE='1'; $env:AI_MODE='offline'; $env:DATABASE_URL='sqlite:///mindmap.db'`. Open http://127.0.0.1:8000/ or the interactive API at http://127.0.0.1:8000/docs. Demo bearer tokens: `demo-student` (student-001), `demo-reviewer` (reviewer assigned to student-001), `demo-other` (student-002). These are intentionally public demo tokens. **Do not expose DEMO_MODE=1 on the internet or use real student data.**

### Dashboard demo

1. Enter `demo-student`, select Load profile (cold start). Upload `sample_data/A1.json`, then A2 and A3. The arithmetic pattern becomes established only at A3. The images are embedded in the JSON and also provided separately.
2. Upload A4, A5 and A6: the pattern improves then resolves. Upload A7, A8, A9: a new recurrence episode becomes established.
3. In History & observations find the `ERR_ARITHMETIC` observation ID in A8. The A8 image actually shows `42 / 6 = 7` while the submitted answer is `8`. Its offline fixture deliberately contains a bad classification to demonstrate correction, not model accuracy. Submit a dispute using its observation ID and a reason. The recurrence loses eligibility.
4. Switch to `demo-reviewer`, load the dispute queue, and view the A8 image using the attempt ID. Enter the dispute ID and the following decision JSON, then click Apply reviewer decision:

```json
{"decision":"approve","justification":"Written division is correct; submitted answer differs.","correction":{"label":"ERR_SUBMISSION","polarity":"support","claim":"Written result differs from submitted answer.","evidence":"42 / 6 = 7; submitted 8","alternative":null}}
```

5. Switch back to `demo-student`, load the profile. The corrected arithmetic pattern has two supports and is not eligible. A submission inconsistency is now observed. Generate a strategy using `sample_data/strategy.json` (or the dashboard default). No causal or score guarantee is made.

### API via curl

```sh
curl -H 'Authorization: Bearer demo-student' http://localhost:8000/api/profile
curl -H 'Authorization: Bearer demo-student' -H 'Content-Type: application/json' \
  --data-binary @sample_data/A1.json http://localhost:8000/api/assessments
curl -H 'Authorization: Bearer demo-student' -H 'Content-Type: application/json' \
  --data-binary @sample_data/strategy.json http://localhost:8000/api/strategy
```

Repeat A1: status `duplicate`, no version increase. A changed payload with the same external assessment ID returns 409 unless `?replace=true` is explicitly requested. Images are validated and normalized to PNG. Missing images give telemetry-only feedback. Exact string grading is used for canonical answers (normalize numerical/multi-choice values upstream). An unknown correct answer remains ungraded. Residence time is not inferred active time.

## Test and reproduce evidence

```sh
python -m pytest -q --junitxml=evidence/tests.xml
python -m benchmarks.run
```

Benchmark writes actual profile snapshots, state transition CSV, baseline and optimized prompts and outputs, local token counts, and CSV/JSON results. `benchmarks.run` seeds nine assessments in a temporary SQLite DB and constructs stress histories in memory. The default tokenizer is a local SentencePiece BPE trained on a separate synthetic corpus; it is **not** a target-model tokenizer. Counts are reproducible local measurements, not API billing. If `tiktoken` and its encoding are available, run `python -m pip install tiktoken` and `python -m benchmarks.run --provider-tokenizer` to count text with `o200k_base`; this still excludes provider framing and images. Preserve the supplied evidence before overwriting if comparing runs. `sample_data/generate.py` reproduces synthetic images and fixtures; do not regenerate unless needed (font/Pillow differences can change image bytes). Provided samples are typeset handwriting-like images, not student handwriting.

Optional UI smoke: start a fresh demo database/server; install Playwright and Chromium in your normal development environment, then run `python -m benchmarks.browser_smoke` (set `BASE_URL` if needed). The submitted environment blocked Chromium navigation with ERR_BLOCKED_BY_ADMINISTRATOR; browser-level execution was not validated. API and local Uvicorn HTTP checks passed.

## Live multimodal path (implemented, provider execution unverified)

Use a **new separate database and asset directory**. Set `AI_MODE=live`, `OPENAI_API_KEY`, and `OPENAI_MODEL` to a model supporting image input and strict JSON-schema output in the Responses API. For example:

```sh
export DATABASE_URL=sqlite:///live-demo.db
export ASSET_DIR=live-assets
export AI_MODE=live
export DEMO_MODE=1   # synthetic local evaluation only
export OPENAI_API_KEY='your-key'  # use secret injection, not a checked-in file
export OPENAI_MODEL='your-supported-vision-model'
alembic upgrade head
uvicorn mindmap.api:app --host 127.0.0.1 --port 8000
```

`mindmap/ai.py` posts selected images and current question data to `https://api.openai.com/v1/responses` with `store:false`, structured output and an output limit. No historical image or profile is sent to the initial diagnosis. It records provider-reported usage when present, handles failure via partial results, and treats every live claim as **pending**. Use reviewer token to POST `/api/observations/{observation_id}/verify` with an approve/reject body (same structure as above) after checking the actual evidence. Unverified live claims cannot enter established memory. Tests mock the HTTP response; no real API call or academic accuracy test was executed. `store:false` is not a guarantee of zero provider retention. The strategy planner and feedback formatting are deterministic; prompt generation and offline response comparison are implemented without an additional text-model call. Live mode is not a student-data deployment approval.

## PostgreSQL deployment

PostgreSQL is the target. SQLite is an explicitly chosen local evaluation convenience. The frozen Alembic migration creates the portable schema; `deployment/postgresql_v1.sql` is generated SQL. SQLite migration upgrade/downgrade/upgrade was executed; PostgreSQL SQL generation was executed but no running PostgreSQL server was available. Docker/Compose execution is unverified here.

```sh
docker compose up --build
# Browser: http://localhost:8000
# Stop: docker compose down (named volumes retained)
```

Use `.env.example` for configuration. Compose uses PostgreSQL 16, a local-only port binding, named volumes and the offline demo by default. Cloud instructions: `deployment/CLOUD.md`.

## Project structure

```
mindmap/contracts.py        typed Pydantic contracts
mindmap/db.py               relational storage definitions, SQLite/Postgres adapter
mindmap/ai.py               offline fixture and real Responses HTTP adapters
mindmap/memory.py           deterministic evidence aggregation and lifecycle
mindmap/context.py          task projection, hard history byte cap, prompt builder and L2 planner
mindmap/service.py          ingestion, revisions, disputes, strategy cache and expiry
mindmap/api.py              FastAPI routes and scoped bearer access
mindmap/templates/          functional HTML/JS dashboard
migrations/                 frozen Alembic initial migration
sample_data/                synthetic JSON, fixture mapping and PNG evidence
benchmarks/                 reproducible benchmark harness
tests/                     automated tests
evidence/                  executed results and artifacts
deployment/                generated PostgreSQL SQL and deployment guidance
```

## Evidence and constraints

- Strict MVP promotion: three adverse eligible independent question-family observations, at least two separate assessments, at least three adverse among the latest six independent opportunities. Three consecutive distinct verified comparable counterexamples across two assessments resolve an established pattern; two indicate improvement. Recurrence after resolution starts a new episode. A9 establishes the new recurrence; restricting A8 reduces it to two. Policy is provisional, not a validated learning measure.
- Timing threshold (demo): residence >=300s and unsuccessful, counter <=180s with correct outcome. Never claims active solving. Cohorts group timed/untimed, navigation, difficulty; difficulty and question family supplied upstream. Real benchmark/calibration is outstanding.
- State snapshots rebuild deterministically from active, current, verified records. A student-scoped transaction prevents partial profile updates; SQLite uses BEGIN IMMEDIATE; PostgreSQL uses row locks and conflict-safe initial creation. This is simpler than the approved target's incremental projection and durable worker queue; full rebuild costs scale with history.
- Prompt selection uses an explicit `historical_budget` as a conservative UTF-8 **byte** ceiling, not a provider-token counter. 1200 bytes in the demonstration, maximum 4000 bytes. Mandatory facts must fit; otherwise fall back to a non-personalized deterministic plan. Current task and provider framing/images are outside this historical budget. No LLM calls to update memory or generate deterministic score/strategy. Strategy cache scoped by profile revision, rules and budget.
- All available telemetry is stored; the MVP accepts per-question enter/leave/answer events and aggregates residence time, checks conflicts, stores order via elapsed timestamps. No active-time inference. Live image selection uses incorrect/slow plus deterministic sampling; offline selects supplied fixture images for controlled test coverage. No automatic reanalysis cache across changed revisions, and no durable job queue yet.
- Profile uses relational evidence plus JSON materialized snapshot. The approved fully normalized pattern/evidence tables, taxonomy graph, per-pattern incremental rebuild, row-level security, detailed intervention metrics, comprehensive deletion/legal holds, cloud object storage and end-to-end production security are future work. Image expiry is implemented conservatively with `Service.expire_images(student, before)`; it restricts dependent image observations, but does not implement complete GDPR-style deletion or backup/provider cleanup. File-system writes are not atomic with DB commits; orphan reconciliation is required before production.
- Live model quality, real student impact, provider billing tokens/cost, live latency, PostgreSQL runtime/concurrency and cloud deployment have not been validated. Offline mock results must not be presented as real LLM output quality. Synthetic fixture A8 intentionally contains a wrong claim.

## Minimal security notes

Use high-entropy student/reviewer-scoped tokens injected via `MINDMAP_ACCESS_JSON` and `DEMO_MODE=0` for non-demo synthetic hosted evaluation. Example: `{"random-long-token":{"student":"student-001","role":"student","actor":"student-001"}}`. The API derives student scope from the token, not a user-supplied ID. Tokens are a prototype access mechanism, not full auth/SSO; secure identity provisioning, TLS, secrets rotation, rate and upload limits, database RLS, audit monitoring and independent privacy review are required before real use. API docs should be gated in production.
