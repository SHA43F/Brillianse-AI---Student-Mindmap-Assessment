# Deploy and share Student Mindmap

For a direct student Overview link, follow [the public synthetic demo update](docs/DIRECT_OVERVIEW.md). The private-code defaults below remain available.

## Recommended: a private-code demo on Render (free hosting option)

No cloud account or URL has been provisioned for you. The source package includes a ready-to-import `render.yaml` Blueprint. Use a GitHub and Render account you control. Offline synthetic operation does not need an OpenAI API key.

### 1. Put the code on GitHub

- Unzip the package. Locate `student-mindmap/README.md`, `render.yaml`, `requirements.txt`, and `mindmap/`.
- At https://github.com/new, create a **private** repository named `student-mindmap`.
- Upload the **contents** of the `student-mindmap` folder to the repository root (not the outer ZIP or an extra nested folder). GitHub Desktop or Git CLI are preferable because the folder has nested directories. Do not upload `.env`, database files, personal data or keys.
- Git CLI alternative (requires Git installed, GitHub authentication, and your actual GitHub username):

```bash
git init
git add .
git commit -m "Student Mindmap feature MVP"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/student-mindmap.git
git push -u origin main
```

### 2. Deploy on Render

1. Open https://dashboard.render.com/ and sign in. Connect your GitHub account and grant access to the private repository.
2. Choose **New → Blueprint**. Select the `student-mindmap` repository and main branch. Render detects `render.yaml`. Review the planned **free Python web service** and apply/deploy it. Do not enable paid resources unless you want them.
3. In the service's **Environment** page, Render generates `STUDENT_ACCESS_CODE` and `REVIEWER_ACCESS_CODE`. Reveal and securely copy each distinct code. Keep `HOSTED_DEMO=1`, `DEMO_MODE=0`, `AI_MODE=offline`.
4. Inspect build/deploy logs. When the service is live, use the actual HTTPS `onrender.com` URL displayed in the dashboard. `https://student-mindmap.onrender.com` is only an example; Render may choose a different URL. Check `/health` returns `status: ok`.
5. Open that real URL, enter the student code, load A1–A9 and generate a strategy. Open the reviewer code in a separate tab, and test the A8 dispute workflow from the README.

Manual web-service alternative if you prefer not to use Blueprint:

| Setting | Value |
|---|---|
| Runtime | Python |
| Root directory | Repository root containing `mindmap/` |
| Build command | `pip install -r requirements.txt` |
| Start command | `python -m mindmap.launch` |
| Instance | Free (temporary demo) |
| Health check | `/health` |
| Environment | `PYTHON_VERSION=3.13.5`, `HOSTED_DEMO=1`, `DEMO_MODE=0`, `AI_MODE=offline`, distinct `STUDENT_ACCESS_CODE`, `REVIEWER_ACCESS_CODE` |

Generate two different secret codes locally if deploying manually: run `python -c "import secrets; print(secrets.token_urlsafe(32)); print(secrets.token_urlsafe(32))"`. Paste each into its own Render environment variable, not in the source repository. The launcher binds to the assigned `PORT` and applies migrations. Do not set fixed local demo credentials on Render.

### 3. Share the link

Copy the actual Render service URL. Send the URL and **student access code privately** to your evaluator. Send the reviewer code separately only to someone authorized to review. These codes grant access to the same mutable synthetic workspace, not separate accounts. For multiple independent evaluators use separate instances or `MINDMAP_ACCESS_JSON` with distinct student IDs and role-scoped high-entropy tokens. Do not place access codes in URLs, commits or publicly posted screenshots. Rotate invite codes after evaluation.

Suggested message:

> Student Mindmap interactive MVP: [your actual HTTPS URL]
> Enter the student invite code provided separately. Load sample assessments A1–A9, inspect the student mindmap and generate a pre-exam strategy. The demo uses synthetic evidence only. Use the separately provided reviewer code to review a disputed observation.

### 4. Free versus persistent hosting

Render Free web services can spin down after 15 minutes without traffic. The local SQLite file and uploaded images are ephemeral: restart, redeploy or spin-down can erase the demo workspace. Reload the included synthetic samples after a reset. Free hosting is appropriate for an evaluator walkthrough, not long-lived records. Confirm plan limits in the current Render dashboard.

For persistent single-instance demo storage, upgrade to an eligible paid web service and attach a persistent disk at `/var/data`. Set `DATABASE_URL=sqlite:////var/data/mindmap.db` and `ASSET_DIR=/var/data/assets`. This starts a fresh database on the mounted volume; export existing synthetic data before changing storage if needed. Check that both locations are on the disk, restart and verify state survives. If you switch from a Blueprint to manual settings, update/disable Blueprint sync as appropriate to avoid reverting paid/disk configuration. Check current prices before accepting any charges. For broader deployment use managed PostgreSQL plus private object storage and separate worker processes as outlined in `deployment/CLOUD.md` (original architectural handover).

Official references (verified for the guide):
- https://render.com/docs/infrastructure-as-code
- https://render.com/docs/blueprint-spec
- https://render.com/docs/deploy-fastapi
- https://render.com/docs/free
- https://render.com/docs/disks

## Optional: Docker on your computer

With Docker Desktop installed: `docker compose up --build`. The included compose configuration uses PostgreSQL and local-only published port 8000. Open http://127.0.0.1:8000. The default local demonstration codes work when `DEMO_MODE=1`; if you copy `.env.example`, set `DEMO_MODE=1` and ensure `HOSTED_DEMO` is not enabled for the local session. This Docker/PostgreSQL runtime was not executed here. SQLite runtime and migration round-trip were executed. Do not publish the local compose service on the public internet.

## Optional live vision integration

Create a separate service/database/assets from offline. Configure `AI_MODE=live`, `OPENAI_API_KEY`, `OPENAI_MODEL` (a model available to your API account with vision and structured outputs), and `MAX_LIVE_ANALYSES_PER_ASSESSMENT` (default 8). Keep access invite-only and set provider spend limits. The service sends selected question images to the Responses API; results are provisional until reviewer verification. Unknown/illegible images and unavailable model calls do not invent findings. The strategy itself is deterministic and consumes no provider tokens. This path is implemented but has not been tested with a live key. Never send real student data until privacy and security requirements are satisfied.

## Troubleshooting

- Build fails: confirm `requirements.txt` and `mindmap/` are at root, inspect first failing log line. Use Python 3.12/3.13; use Dockerfile if native dependency installation is incompatible.
- Startup fails: confirm the two distinct codes are set and at least 24 characters; `DEMO_MODE=0`; check that the database/asset path is writable. A previous unversioned SQLite file needs migration/baseline handling; use a fresh demo DB instead.
- Service slow or initial loading page: free instances may be waking after idle.
- Missing sample results: offline sample fixture keys match only exact inputs. Arbitrary images are not interpreted in offline mode.
- No personalized plan: selected exam rules must match relevant evidence cohorts; low budget intentionally falls back to a generic strategy.
- Do not use this invite-only MVP for production student data. It is not yet a privacy-compliant production system; backups and provider deletion, security hardening, job durability and independent model evaluation remain gates.
