# Student Mindmap — interactive feature MVP (v2.0)

An invite-scoped product demonstration for competitive-exam aspirants: ingest completed assessments, interpret optional rough work, track evidence-backed intelligence, generate rule-aware exam plans and review disputed observations. The dashboard is responsive; no editing JSON or copying IDs is needed for the guided workflow.

**Direct Overview update:** See [automatic student access and restart/redeploy instructions](docs/DIRECT_OVERVIEW.md). Local demo opens Overview automatically; hosted access stays private unless explicitly enabled.

**Overview refresh:** See [the reference-style dashboard and A2 improvement update](docs/OVERVIEW_UPDATE.md).

**Start here:** [Deployment and sharing guide](DEPLOY.md) · [Original assessment prototype and benchmark documentation](docs/ASSESSMENT_BASELINE.md) · [Current test evidence](evidence/feature_test_run.txt).

## Run on your computer (no API key)

Install Python 3.12 or 3.13, unzip and open a terminal **in the `student-mindmap` folder** (the folder containing this README).

```bash
python -m venv .venv
# macOS/Linux:
source .venv/bin/activate
# Windows PowerShell instead: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m mindmap.launch --local-demo
```

Open http://127.0.0.1:8000. Click Student or enter `demo-student`; Reviewer is `demo-reviewer`. They intentionally access the same synthetic workspace. These fixed codes must never be used on a public service. The local SQLite database and image assets are stored under `data/`. The launcher applies Alembic migrations before startup. If you used the previous assessment version, back up your old database and follow the migration instructions rather than pointing this launcher at an unversioned database. The default v2 path is separate from the old `mindmap.db`.

## 5-minute evaluator journey

1. Open the local demo. Overview starts with no evidence. Click **Load A1** then A2 then A3. Mindmap shows the arithmetic pattern moving from observed to established.
2. Continue samples A4–A6; positive verified examples resolve the weakness. Load A7–A9 to demonstrate recurrence. Or load all remaining samples at once.
3. Open **Exam strategy**, select your exam rules, generate the plan and click **Compare prompt efficiency**. View actual byte counts and local BPE proxy counts, the compact prompt and whether the deterministic outputs match. The raw baseline is calculated locally, never sent to an LLM.
4. Open **Assessment feedback**, select A8, view original rough work and dispute the arithmetic observation. A8's offline fixture contains a deliberately incorrect diagnosis. The original written calculation is correct but differs from the submitted answer. Add a corrective note or image if desired. Pending review removes that observation's support.
5. In a separate browser tab sign in as reviewer. Open **Reviews & disputes**; inspect original evidence and optional correction, choose Approve, select **Submission inconsistency**, write a verified claim such as “Written result differs from submitted answer”, evidence such as “Final line compared with submitted answer”, justification and confirm the review. The reviewer—not the AI—owns the decision. Return to student tab, Refresh, and open Mindmap. Recurrence becomes ineligible; independent support is two. Rejection would restore valid evidence instead.
6. Try **Add assessment** for your own synthetic data. Use an objective question, exact expected answer, question family, subject, optional topic, residence time and optional JPEG/PNG rough work. Detailed navigation events and advanced section constraints are supported by the JSON import; see `sample_data/A1.json`. No image means no invented method diagnosis. Offline mode recognizes only the included exact sample fixtures; arbitrary images require live mode for candidate extraction.
7. **Workspace & evidence** exports the current profile and history, or clears the offline synthetic workspace. A shared student access code allows all its holders to make changes, including clearing the workspace. Use a separate instance or scoped student tokens for independent evaluators.

## Feature coverage and execution modes

| Capability | Implementation |
|---|---|
| Ingestion | Manual form (up to 20 questions), JSON import (up to 200 questions/8 MiB), validation, duplicate/revision handling, optional per-question images, residence/events |
| Post-exam feedback | Scored objective attempts, observed timing, evidence, limitations, question-level claims, active longitudinal priorities |
| Memory | Persistent six-dimensional profile, canonical labels, independent family support, observed/established/improving/resolved/recurrence states, revision timeline |
| Exam planning | Deterministic L2 section order, capped allocation, review reserve, deferral/marking guidance and relevant memory; not score-optimal |
| Context | Eligibility, cohort and subject filtering, mandatory evidence fallback, bounded historical UTF-8 bytes (max 4,000); actual local BPE comparison on demand |
| Review | Separate student/reviewer invite roles, source images, corrective note/image, approved/rejected decisions and reassessment |
| Offline | Exact synthetic fixture interpretations; no external inference or API charges |
| Live | Real Responses API multimodal adapter, configurable model and per-assessment call cap; human review required to verify candidates; live calls untested here |
| Persistence | SQLite verified locally; PostgreSQL-compatible schema and migrations supplied, not runtime-tested here |

## Optional live mode (synthetic data only)

Use a **different** database and assets path from offline. Configure server environment variables before launching: `AI_MODE=live`, `OPENAI_API_KEY`, `OPENAI_MODEL` (an available vision + structured-output-capable model), `MAX_LIVE_ANALYSES_PER_ASSESSMENT` (default 8). Use valid invite secrets if hosted. The key stays server-side; never enter it in the dashboard, expose it in a Git repository, or share it. API usage is billed separately by the provider. Do not enable live mode on an unrestricted public instance; set provider spending limits. The strategy is deterministic and does not spend LLM tokens. Live image analyses are explicitly pending until reviewer verification. The synthetic offline dataset cannot be mixed into live student memory. See `DEPLOY.md`.

## Test and reproduce

```bash
python -m pytest -q
python -m benchmarks.run
# optional browser smoke test (requires Playwright and a Chromium browser)
python -m pip install playwright
python -m playwright install chromium
python -m benchmarks.feature_browser
```

`evidence/feature_test_run.txt` records the new suite (32 tests); `evidence/feature_browser_run.txt` records the Chromium test with real FastAPI in-process transport. The preview images are actual screenshots from that test. Direct browser navigation was blocked by the test environment; the separate HTTP startup smoke is recorded. Prior assessment benchmark results in `evidence/benchmark_results.*` are historical measurements, not newly executed provider inference. The UI calculates a fresh local comparison from the current workspace. Run `alembic upgrade head` against a new database or an Alembic-managed 0001 database to add corrective evidence fields. PostgreSQL v2 SQL is in `deployment/postgresql_v2.sql`.

## Project layout

- `mindmap/api.py`, `launch.py`: scoped API, readiness, launcher and bounded request handling.
- `mindmap/service.py`, `memory.py`, `context.py`, `ai.py`: ingestion, state, strategy/context, model integration.
- `mindmap/templates/`, `mindmap/static/`: dashboard HTML/CSS/JS.
- `migrations/`: Alembic revisions; `sample_data/`: synthetic assessments/fixtures/images.
- `tests/`, `benchmarks/`, `evidence/`: reproducibility and validation.
- `render.yaml`, `Dockerfile`, `compose.yaml`, `DEPLOY.md`: deployment options.

## Important boundaries

This is a complete interactive **assessment feature MVP**, not a production platform. It still uses synchronous ingestion, single-process mutation locks, history replay on updates and local private image files. High-entropy invite codes are not a full identity provider or institutional authorization system; the shared evaluator workspace is mutable. No active public link has been provisioned. Real-model response quality, provider tokens, actual PostgreSQL/cloud runtime, high concurrency, independent educational outcomes, and backup/provider deletion have not been validated. Strict source evidence, rate limits, independent review, privacy/consent, durable workers, managed storage, real auth and security/load testing are needed before serving real students. See the original PM-focused assessment for approved production architecture and requirements; implementation differences are intentional and disclosed.
#   B r i l l i a n s e - A I - - - S t u d e n t - M i n d m a p - A s s e s s m e n t  
 