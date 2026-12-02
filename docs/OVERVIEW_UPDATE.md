# Overview design and early improvement demo

The Overview follows the supplied image: dark green sidebar, pale mint workspace,
priority and improvement cards, and concept-focus, next-action and trust cards.
Feedback, practice focus (mindmap), strategy, evidence/disputes, assessment entry,
workspace export and reviewer authentication remain available. Charts and titles
use the signed-in workspace's actual data. Empty states never invent progress.

## First two samples

- A1 remains the baseline: 0/1 correct, 0% accuracy, 360 seconds per question.
- A2 retains its original rough-work fixture and adds four correct algebra answers
  at 120 seconds each: 4/5 correct, 80% accuracy, 168 seconds mean residence per
  question. Total A2 residence is 840 seconds within its 1,200-second exam.
- The new progress card shows **Accuracy is improving** after A2, labels the
  comparison as an **early signal**, and displays both question counts. This is
  descriptive progress, not a mastery or causality claim. Different question mixes
  and sample sizes can affect the rates; controlled matched-item evaluation is
  still needed to measure learning gains.
- The established-pattern thresholds and the original nine-stage arithmetic
  evidence/dispute/reviewer lifecycle are unchanged. Correct added questions have
  no rough-work images; no solving-method observations are invented for them.

The new scoped `/api/progress` endpoint compares the most recent two assessments
with matching subject, concept, cohort, assessment kind and full exam rules. It
ignores ungraded answers and does not compare timing when either group has missing
or conflicting timing. The chart includes up to five matching assessments.

## Existing sample workspaces

If the old A2 is already loaded, the guided-demo panel offers **Update existing A2
demo**. Click it to create a new A2 revision with the four extra questions; the
previous revision and other assessments remain stored. This is an explicit action,
never an automatic reset. A2 cannot be silently replaced by the usual sample-load
button. Custom records that do not match the old sample do not show this shortcut.
Use **View A1 → A2 improvement** to revisit the first comparison after loading later
samples. Upgrading A2 opens that comparison automatically. Refresh returns the card
to the latest comparable results.

## Apply and restart

The delivery package contains an installer and only changed/new source files. The
installer defaults to `C:\Users\DELL\Downloads\student-mindmap`, verifies the
existing source files match the inspected version, backs up replaced files, and
copies the update. It does not touch database files, assets, secrets or .venv.

1. Stop the running application with Ctrl+C.
2. Run the supplied `Apply-Overview-Update.ps1` from PowerShell. It extracts its
   neighboring ZIP, validates hashes, applies files, then removes only its temporary
   extraction directory. It does not alter the PowerShell execution policy.
3. Restart:

```powershell
cd C:\Users\DELL\Downloads\student-mindmap
$env:PUBLIC_STUDENT_DEMO='1'
.\.venv\Scripts\python.exe -m mindmap.launch --local-demo
```

4. Open http://127.0.0.1:8000/ and refresh. Load A1 then A2; if A2 already exists,
   use the upgrade button. For hosted deployments, push the changed files and
   redeploy. Existing public-demo/offline settings and reviewer secrets stay as
   configured. No schema migration beyond the launcher's existing migrations is
   needed.

## Changed files

- `mindmap/templates/dashboard.html`: sidebar, header, five reference-style cards,
  guided demo and legacy-A2 upgrade control; detailed metrics/history remain in an
  expandable section.
- `mindmap/static/app.css`: emerald/mint design, rounded panels and responsive rules.
- `mindmap/static/app.js`: data-driven cards and chart, working navigation,
  progress refresh and explicit sample upgrade.
- `mindmap/progress.py`: comparable-assessment progress calculations.
- `mindmap/api.py`: authenticated/scoped progress route and explicit sample-revision
  parameter; student/reviewer authorization and offline guards remain in force.
- `sample_data/A2.json`, `sample_data/generate.py`: four additional scored answers,
  kept in both the delivered sample and generator.
- `tests/test_progress.py`: early progress, comparable conditions, decline,
  invalid/scoped access and legacy sample replacement coverage.
- `tests/test_core.py`: expiry still verifies retention of deterministic timing
  observations; now checks three supporting and four counter observations from the
  expanded sample instead of assuming the old dataset's eligibility result.
- `benchmarks/public_demo_browser.py`: updated heading and progress API checks.
- `README.md`, `.gitignore`: guide link and exclusion of installation backups.
- This guide: installation and usage.

## Verification

- 41 automated tests passed (one existing dependency deprecation warning).
- Real local HTTP checks returned 200 for the root URL and session, profile,
  history, disputes, revisions and progress APIs.
- Browser inspection confirmed the reference-style desktop layout, empty/baseline/
  improvement states, A2 feedback (15/20 marks and 80% accuracy), working navigation
  and recommendation action, old-A2 revision upgrade, the complete nine-sample
  timeline, first-comparison replay, reviewer sign-in and return to student access.
  The browser console showed no warnings or errors during these checks.
- The installer successfully applied and verified all 13 files on a disposable
  copy of the existing application and created backups.
- Responsive CSS is included; the mobile breakpoints were not visually verified in
  this session. Cloud hosting, PostgreSQL and live AI were not exercised.

The original Downloads application has not been changed by this update session:
the current session permits file writes only inside the chat workspace. The
installer is provided to apply the reviewed change locally. The temporary preview
at http://127.0.0.1:8768/ uses separate synthetic test data.
