# Direct student Overview

Local startup now opens the student Overview without an access code:

```powershell
cd C:\Users\DELL\Downloads\student-mindmap
py -3.13 -m mindmap.launch --local-demo
```

Stop the existing server with Ctrl+C before restarting. If dependencies are missing,
create and use a virtual environment:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m mindmap.launch --local-demo
```

Open http://127.0.0.1:8000/ and refresh after restarting. Local demo defaults to
automatic student access. If PUBLIC_STUDENT_DEMO was explicitly set to 0, set
`$env:PUBLIC_STUDENT_DEMO='1'` first. Local reviewer access remains available via
**Switch access**, then **Reviewer** (local mode only).

## Hosted synthetic demo

Hosted and ordinary invite deployments remain private by default. The supplied
render.yaml intentionally keeps its private defaults. To share a direct Overview
link, set these environment values on the existing service and redeploy the updated
code:

```text
PUBLIC_STUDENT_DEMO=1
DEMO_MODE=0
HOSTED_DEMO=1
AI_MODE=offline
```

Keep your existing high-entropy invite secrets private. Share just the service URL.
Anonymous visitors receive only the student role in the reserved
`public-synthetic-demo` workspace. They can load samples, add synthetic assessments,
generate strategies, dispute observations, export and clear this shared workspace.
Anyone with the link can change this demo data. Never put private records in that
workspace. Existing invite workspaces (including student-001) remain separate and
are not exposed or migrated. Existing local student-001 records also remain stored;
the new public demo starts separately.

Reviewer authentication is unchanged. To review the public demo, add a separate
high-entropy reviewer token in the server's MINDMAP_ACCESS_JSON environment setting:

```json
{"REPLACE_WITH_NEW_RANDOM_SECRET_OF_24_OR_MORE_CHARACTERS":{"student":"public-synthetic-demo","role":"reviewer","actor":"public-demo-reviewer"}}
```

Generate a real random token, replace the example key, and merge this entry with any
existing JSON entries rather than overwriting them. Existing REVIEWER_ACCESS_CODE
continues to review student-001; it does not automatically gain another workspace.
Use **Switch access**, enter the public demo reviewer token, and submit. No reviewer
token is included in HTML, JavaScript, URLs, or anonymous session responses.

To restore invite-only behavior, set PUBLIC_STUDENT_DEMO=0 and restart/redeploy.
Live AI refuses to start with public demo enabled; use PUBLIC_STUDENT_DEMO=0 for
AI_MODE=live. Fixed local demo codes remain forbidden on hosted services.

## Changed files and behavior

- mindmap/api.py: optional anonymous student actor, dedicated workspace and lock,
  offline-only startup guard, root-page demo marker, health/session demo status.
  Explicit invalid credentials still return 401; reviewer-only actions still require
  the reviewer role. Production defaults remain invite-only.
- mindmap/static/app.js: automatically fetch session and dashboard data on public
  demo pages without sending an empty bearer token; open Overview; retain explicit
  access switching, reviewer sign-in and return to student Overview.
- mindmap/templates/dashboard.html: return-to-student control and shared-demo text.
- mindmap/ai.py: recognize the locally sanitized encoding of bundled fixture images
  on Windows, only after verifying each original image/question/answer fixture key.
  Changed or unknown evidence remains unrecognized. Text reads explicitly use UTF-8.
- compose.yaml: local Docker demo defaults to direct student access; override
  PUBLIC_STUDENT_DEMO=0 for private/live operation. Published port stays loopback.
- .env.example: public demo setting defaults to 0 for hosted/private configuration.
- tests/test_public_demo.py: root/dashboard, isolation, reviewer authorization,
  invalid invites, local defaults, explicit disable and live-mode guard coverage.
- tests/test_fixture_portability.py: fixture recognition after sanitization, and
  rejection of changed evidence or answers.
- benchmarks/feature_browser.py: explicit UTF-8 input reads and SQLite handle cleanup
  for Windows.
- benchmarks/public_demo_browser.py: real launcher, HTTP and browser smoke test with
  disposable data and a hidden installed Edge browser; requires optional Playwright.

No database schema migration is required. Normal launcher migrations still run.
The existing deployment guide covers initial hosting; this document overrides its
student-login steps when PUBLIC_STUDENT_DEMO=1. No remote deployment is performed
by editing this local folder. Commit/push the changed files to your connected
repository, then redeploy the service and check `/health` reports
`public_student_demo: true`.
