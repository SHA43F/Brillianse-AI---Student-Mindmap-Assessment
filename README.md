<div align="center">

# Student Mindmap

### Turn assessment evidence into a better next step.

An interactive learning-intelligence prototype for understanding mistakes, tracking progress, and planning the next exam.

![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API%20layer-009688?logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-Persistent%20state-D71F00)
![Demo](https://img.shields.io/badge/Demo-Synthetic%20data-176E66)

[Overview](#overview) · [Try the demo](#try-the-demo) · [Architecture](#architecture) · [Memory model](#memory-model) · [Efficient prompting](#efficient-prompting) · [Implementation](#implementation-map)

</div>

---

## Overview

Student Mindmap connects completed assessments to an evolving, evidence-backed student profile. It helps students understand **what went wrong, which patterns recur, what is improving, and what to practice next**.

The application preserves the evidence behind its findings. Students can inspect an observation, challenge it, and have a reviewer correct it. A correction recalculates the affected memory and invalidates outdated strategy results.

The included experience is a **working MVP with synthetic data**. Its progress signals are descriptive, and its exam strategy is a rules-based heuristic. It does not promise score improvements or infer mastery from a single result.

## What you can do

| Experience | What it provides |
| :--- | :--- |
| **Overview** | Priority insight, comparable progress, concept focus, next action, and evidence controls. |
| **Assessment entry** | Manual questions, JSON imports, optional rough-work images, scoring, and timing validation. |
| **Feedback** | Question-level outcomes, observations, source evidence, and explicit limitations. |
| **Practice focus** | Six memory dimensions and the profile's revision history. |
| **Exam strategy** | Section order, time allocation, review reserve, and evidence-informed actions within exam rules. |
| **Evidence and review** | Student disputes, corrective evidence, reviewer decisions, and memory recalculation. |
| **Workspace tools** | Profile/history export and explicit clearing of the offline synthetic workspace. |

## Try the demo

### Run locally

Use **Python 3.12 or 3.13**. From the repository root, run the following in Windows PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:AI_MODE='offline'
$env:PUBLIC_STUDENT_DEMO='1'
.\.venv\Scripts\python.exe -m mindmap.launch --local-demo
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. The student Overview opens directly. These commands use the environment's Python executable directly, so PowerShell script activation is unnecessary.

<details>
<summary><strong>macOS / Linux commands</strong></summary>

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
AI_MODE=offline PUBLIC_STUDENT_DEMO=1 .venv/bin/python -m mindmap.launch --local-demo
```

Use the corresponding Python 3.12 command if that is your installed supported version.

</details>

Local state is stored in `data/mindmap.db` and `data/assets/`. The launcher applies the existing Alembic migrations before starting. No API key is needed for the offline demonstration. Use a fresh database or follow the migration guidance for an older, unversioned prototype database.

### A five-minute walkthrough

1. **Load A1.** Inspect the baseline, its rough work, and the first arithmetic observation.
2. **Load A2.** The updated sample adds four correct, faster answers. Overview shows an early improvement signal.
3. **Open Feedback and Practice focus.** Connect the score to its source observations and the current memory state.
4. **Continue A3-A9.** Watch the arithmetic pattern establish, improve, resolve, and require reassessment when it recurs.
5. **Generate an exam strategy.** Set the rules and select **Compare prompt efficiency** to inspect the compact context.
6. **Challenge A8.** Its intentionally incorrect fixture diagnosis demonstrates the dispute workflow.
7. **Switch to reviewer access.** Inspect the evidence and approve a corrected **Submission inconsistency** claim. Return to the student workspace and refresh.

For the **local-only demo**, choose **Switch access**, then **Reviewer**, or enter `demo-reviewer`. The optional student code is `demo-student`. Both refer to the same synthetic workspace. Fixed demo codes are forbidden on hosted deployments.

If the old A2 is already loaded, use **Update existing A2 demo**. This creates a new assessment revision and retains the previous revision. **View A1 → A2 improvement** reopens the first comparison after later samples have been loaded.

### What changes after the second sample?

| Measure | A1: baseline | A2: early improvement |
| :--- | ---: | ---: |
| Correct answers | 0 / 1 | 4 / 5 |
| Assessment accuracy | 0% | 80% |
| Mean recorded residence per graded question | 360 seconds | 168 seconds |
| Arithmetic-pattern state | Observed | Observed |

**Improvement and established memory are different signals.** A2 improves the descriptive outcome while the arithmetic pattern still lacks enough independent support to become eligible. Different question mixes and sample sizes prevent a causal learning-gain claim.

## Architecture

```mermaid
flowchart TD
    UI["Browser: Overview, feedback, practice and review"]
    API["FastAPI: scoped identity, roles and validation"]
    SVC["Service: ingestion, revisions, disputes and strategy"]
    PROVIDER["Evidence provider: offline fixtures or live candidates"]
    DB[("Relational source records and versioned snapshots")]
    ASSETS["Private rough-work assets"]
    MEMORY["Deterministic memory projection"]
    PROGRESS["Comparable assessment progress"]
    CONTEXT["Bounded context and rules-based planner"]

    UI --> API --> SVC
    SVC --> PROVIDER
    SVC --> DB
    SVC --> ASSETS
    SVC --> MEMORY
    SVC --> PROGRESS
    MEMORY --> CONTEXT
    CONTEXT --> SVC
```

The MVP uses a synchronous service pipeline, per-workspace mutation locks, database transactions, and uniqueness constraints. Provider calls run before the database write transaction; the service rechecks the active source revision before committing.

The browser uses HTML, CSS, and vanilla JavaScript. FastAPI exposes the application API, SQLAlchemy persists records, and pure Python functions project memory and select task-relevant context. SQLite is verified locally; a PostgreSQL-compatible schema and migrations are supplied.

## Ingestion and state updates

```text
Manual form / JSON / synthetic sample
                  ↓
Validate contract and exam rules
                  ↓
Normalize scoring, timing and images
                  ↓
Check fingerprint and active revision
                  ↓
Prepare evidence and provisional analyses
                  ↓
Commit assessment, attempts and observations
                  ↓
Reproject memory and increment profile version
                  ↓
Refresh feedback, progress and strategy context
```

- **Idempotency:** an identical payload returns `duplicate` without advancing the profile version.
- **Explicit replacement:** a changed payload under the same assessment ID requires `replace=true`. The prior assessment remains stored as an inactive revision.
- **Evidence discipline:** no image means no invented solving-method diagnosis. Missing or failed analysis remains visible as a limitation.
- **Timing discipline:** navigation events can derive or validate residence. Conflicting timing is not treated as verified.
- **Scoring boundary:** objective answers use trimmed-string equality against the supplied answer key; arbitrary semantic grading is not implemented.
- **Versioned recommendations:** a profile change prevents reuse of a strategy cached against an older version.

## Data model

| Entity | Stores | Why it matters |
| :--- | :--- | :--- |
| `students` | Workspace ID, current profile version, profile JSON. | Fast access to current derived memory. |
| `assessments` | External ID, source revision, rules, fingerprint, active state. | Duplicate detection and explicit source replacement. |
| `attempts` | Question family, scope, cohort, normalized payload, image hash/reference. | Traceable question-level evidence. |
| `observations` | Claim, polarity, verification, origin, revision, current/restricted flags. | Controlled admission of evidence into memory. |
| `profile_revisions` | Version, reason, timestamp, snapshot. | An inspectable memory history. |
| `disputes` | Observation revision, reason, corrective evidence, status, reviewer decisions. | Challenges tied to precise source evidence. |
| `recommendations` | Profile version, rules/budget fingerprint, strategy payload. | Version-aware strategy caching. |

Student-owned relationships use `student_id` and composite keys to preserve workspace boundaries. Original image storage paths are excluded from the raw-history prompt representation.

## Memory model

The profile contains six dimensions:

| Dimension | Representation |
| :--- | :--- |
| **Conceptual mastery** | Descriptive accuracy, coverage, family counts, and timing by subject/concept and cohort. |
| **Problem-solving approaches** | Methods directly evidenced in the selected attempts. |
| **Error patterns** | Independent support for scoped error labels. |
| **Time management** | Timing heuristics and recorded residence, with explicit uncertainty. |
| **Improvement trends** | Evidence-state transitions; outcome progress is also exposed separately. |
| **Feedback effectiveness** | Comparable follow-up associations, with adoption unknown and causality unestablished. |

Only **current, verified, unrestricted** observations contribute to memory. Repeated questions from one family do not manufacture independent support.

Establishment requires at least **three supporting families across two assessments**, evaluated within the latest six family observations. After establishment, counterevidence can improve or resolve a pattern. New support after resolution starts a reassessment episode.

| Samples | Arithmetic state | Eligible for personalization |
| :--- | :--- | :---: |
| A1-A2 | `observed` | No |
| A3-A4 | `established` | Yes |
| A5 | `improving` | Yes |
| A6 | `resolved` | No |
| A7-A8 | `reassessment_required` | No |
| A9 | `established` | Yes |

These are the included fixture sequence's results, not a mandatory path for every student. Corrections and out-of-order assessments trigger replay of the eligible source evidence.

## Efficient prompting

Student Mindmap retains detailed source history but builds a **bounded, task-specific projection** for exam planning.

1. Filter relevant subjects and timed/navigation cohorts.
2. Admit sufficiently supported statistics and eligible patterns.
3. Preserve mandatory statistics and high-impact time evidence.
4. Fit optional patterns by support per serialized byte.
5. Serialize a compact JSON prompt containing instructions, current rules, and selected facts.
6. Fall back to a generic rules-based plan if mandatory history cannot fit.

The history budget is measured in **UTF-8 bytes**, with an API maximum of 4,000. It does not include provider framing or image tokens. Strategy retrieval matches subject and timing/navigation cohorts; the progress comparator uses stricter matching, including full exam rules.

### Measured synthetic example

A documented run using A1-A9 and a 1,200-byte history budget produced:

| Measure | Full history | Compact context |
| :--- | ---: | ---: |
| Complete prompt size | 31,435 bytes | 850 bytes |
| Local BPE proxy count | 22,100 | 570 |
| Selected history | — | 413 bytes |

The complete compact prompt was **97.3% smaller by bytes** in that run. Both prompts produced the same deterministic plan. Counts can vary between runs as generated record IDs change.

These are **local measurements**, not live provider token usage or cost savings. The tokenizer is a bundled BPE proxy. Equal deterministic outputs do not establish equal LLM quality.

**The implemented exam planner runs locally.** Prompt construction and comparison demonstrate context efficiency; strategy generation does not make a live LLM call.

## Review and correction

A student dispute immediately restricts the challenged observation and recalculates memory. A reviewer can then:

- **Approve:** create a new, verified observation revision with a corrected claim.
- **Reject:** restore the original evidence when the dispute is not supported.
- **Request evidence:** keep the finding restricted while more information is gathered.

In the A8 demonstration, the corrected finding becomes a submission inconsistency. Arithmetic support falls from three families to two, so the recurring arithmetic pattern becomes ineligible. The profile advances and the previous strategy cache is no longer reused.

Live model candidates require reviewer verification before influencing memory. Reviewer decisions are enforced by API roles, not just hidden buttons.

## Execution modes and access

| Mode | Behavior |
| :--- | :--- |
| **Offline synthetic demo** | Exact labeled sample fixtures; deterministic scoring, memory, progress, and strategy. No external inference or API charges. |
| **Optional live analysis** | Multimodal candidate extraction for selected rough-work images. Candidates remain pending until review. |
| **Public student demo** | Explicitly enabled anonymous student access to a dedicated, shared synthetic workspace. Offline mode is required. |
| **Invite access** | Role- and workspace-scoped access codes. Hosted access remains private unless the public student demo is explicitly enabled. |

Public visitors can change the shared demo data, including clearing it. Use synthetic information only. Live analysis must use separate storage from offline data; it cannot run with public student demo access enabled.

For the direct-Overview behavior, hosting update notes, and access boundaries, see [DIRECT_OVERVIEW.md](docs/DIRECT_OVERVIEW.md).

## Implementation map

```text
mindmap/
├── api.py                 # Scoped API, roles, request limits
├── contracts.py           # Validated assessment and review contracts
├── service.py             # Ingestion, revisions, review and caching
├── db.py                  # Relational schema and database connections
├── memory.py              # Deterministic memory projection
├── progress.py            # Comparable outcome trends
├── context.py             # Context selection, prompts and planner
├── ai.py                  # Offline fixtures and live candidate adapter
├── templates/             # Dashboard structure
└── static/                # Browser styling and interactions
sample_data/               # Nine reproducible assessments and fixtures
tests/                     # Regression tests
benchmarks/                # Prompt and browser checks
migrations/                # Database migrations
docs/                      # Project explanations and update guides
```

## Verification

Run the regression suite from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The current update recorded **41 passing automated tests**. Browser checks also covered the Overview, A2 feedback, navigation, old-A2 upgrade, nine-sample timeline, first-comparison replay, and reviewer switching. This records local verification, not a continuously updated CI status.

Optional browser checks require Playwright and an appropriate browser:

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m benchmarks.public_demo_browser
```

The public-demo browser check uses installed Microsoft Edge and disposable test data. Tests cover workspace isolation, reviewer authorization, progress comparability, revision handling, memory lifecycle, and correction behavior. See [tests](tests/) and [benchmarks](benchmarks/) for the implementation.

## Scope and limitations

This is a complete interactive assessment-feature prototype, not a production student platform.

- Ingestion is synchronous; memory is recomputed through source-history replay.
- Mutation locks are process-local, and image storage uses private local files.
- Invite codes are not a full identity-management system.
- Strategies are feasible heuristics, not score-optimal plans.
- Residence is recorded time, not proof of active solving or recoverable wasted time.
- Synthetic fixture behavior does not establish real-model accuracy or educational outcomes.
- Cloud reliability, PostgreSQL runtime, real provider token usage, and high-concurrency operation were not validated in the documented run.

Durable workers, managed storage, broader authorization, retention workflows, and independent academic/model evaluation remain future work. No vector database, embedding retrieval, or autonomous LLM memory writer is implemented.

## Further reading

- [Overview design and early improvement](docs/OVERVIEW_UPDATE.md)
- [Direct student Overview and access configuration](docs/DIRECT_OVERVIEW.md)
- [Original assessment baseline and benchmark documentation](docs/ASSESSMENT_BASELINE.md)
- [Relational schema implementation](mindmap/db.py)
- [Example assessment](sample_data/A1.json) and [strategy request](sample_data/strategy.json)

---

<div align="center">

**Assess → Understand → Practice → Review → Update**

Evidence stays traceable. Memory stays revisable.

</div>
