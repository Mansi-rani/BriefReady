# BriefReady

**Live workspace:** [https://briefready-puce-one.vercel.app](https://briefready-puce-one.vercel.app)

BriefReady turns unstructured client messages into editable, evidence-linked project briefs. The workspace preserves the original message, groups requirements as confirmed, unclear, or missing, and supports a clarification reply loop.

## Run locally

Opening `frontend/index.html` directly shows the labelled cached example. Analysis, edits, and reply processing require the API. A failed request leaves the current draft intact and offers a retry or the cached example.

To run the full API, use Python 3.12 or newer. From the repository root in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [the workspace](http://127.0.0.1:8000) or [the API documentation](http://127.0.0.1:8000/docs). On macOS or Linux, use `.venv/bin/python` in place of the Windows interpreter path. The server serves the static frontend from the same origin.

Open the workspace on port 8000 to use the API. The frontend calls its own origin by default. If hosting the frontend separately, rewrite `/analyse`, `/review`, `/example`, and `/health` to the backend as shown in `docs/vercel.example.json`.

The default **auto** mode uses the configured Claude semantic extractor when both `ANTHROPIC_API_KEY` and `CLAUDE_MODEL` are present; otherwise it falls back to the deterministic **local** extractor. The API response and `/health` endpoint report which engine is active. Local mode works without credentials but only recognises a limited vocabulary. Select **Load example**, edit the message, and choose **Analyse request**. Select a source quote to locate its original wording. Use **Edit** to supply a value and supporting client quote. Edits without valid evidence remain unclear. Copy questions or paste a reply to update the brief and view its change history. BriefReady does not store client text by default. Users may explicitly choose **Save on this device** to store and restore a workspace in the current browser profile; it is not synced to an account or uploaded to the server. Choosing **Stop saving** clears the local copy. Browser storage is not encrypted by this application, so do not opt in on a shared device or with sensitive client data.

## Semantic AI extraction

Copy `backend/.env.example` to `backend/.env` and set `EXTRACTION_MODE=auto` (or `claude` to require the provider), `ANTHROPIC_API_KEY`, and `CLAUDE_MODEL` to an available model ID. Set `CLAUDE_MAX_TOKENS=4096` and `CLAUDE_MAX_REQUESTS=25` for the documented defaults, then restart the server. Claude mode sends client messages and replies to Anthropic and can incur API charges. The request counter is process-local and resets when the backend process restarts; it is not a global or daily billing ceiling and can be bypassed by multiple server instances. Configure a provider-side spend limit and platform-level rate limiting before exposing Claude mode publicly. Never commit the API key or paste it into chat; store it as a private environment secret in the deployment platform. Review your data-handling requirements before enabling it.

Set a model ID available to your Anthropic account. The cached example and local mode make no provider calls.

## API

`POST /analyse` accepts a message and project type, with optional reply history and reviewed fields. Reviewed values require matching `reviewed_evidence` to be confirmed. `POST /review` validates a single edit without calling the provider.

```json
{
  "client_text": "We need a bakery website with online ordering. Launch in two weeks; launch in two months.",
  "project_type": "web",
  "reply_text": "Launch in two months. Budget $5,000.",
  "prior_replies": [],
  "reviewed_fields": {}
}
```

The response includes the original text, required-field readiness counts and percentage, three requirement groups, verification results, prioritized questions, and change history. After analysis, use **Export PDF** in the brief review to open a print-ready report containing the original request, field statuses, supporting evidence, clarification questions, replies, and change history. Choose **Save as PDF** in the browser print dialog. Export is disabled while the source is stale or an analysis is running. Evidence identifies the original message or indexed reply and preserves earlier statements after resolution. Optional scope information does not affect readiness. Supported project types are `web`, `mobile`, `branding`, `software`, `business`, and `other`. The semantic extractor can map unfamiliar feature wording to the supported requirement fields while preserving source-language quotations; local mode remains English-pattern based and limited. `GET /health` reports the configured mode, active engine, and whether AI credentials are configured (never their values), and `GET /example` returns a local example.

## Tests and benchmark

From `backend` with the virtual environment’s Python, run

```powershell
..\.venv\Scripts\python.exe -m pytest tests/ -v
..\.venv\Scripts\python.exe -m tests.benchmark
```

The retained standalone browser extractor has a separate regression test, `node frontend/test-local-extractor.cjs`. Browser workspace persistence is checked with `node frontend/test-workspace-store.cjs`. The workspace uses the API and a fixed cached example. Regenerate the example after changing extraction rules with `python -m deploy.generate_cached_example` from the repository root.

The benchmark evaluates 21 labelled web requests using the local extractor (10 ordinary and 11 adversarial cases). The latest verified working-branch CI run (commit `d8f60731f6d650fdc64969935de6e9cf51caa03a`) passed 146 backend tests on Python 3.12 and the Python 3.13 suite, plus browser extractor regression, workspace persistence, accessible navigation, mobile browser end-to-end smoke tests, and a live Render deployment smoke test. The 21-case labelled benchmark reported zero false-confirmed cases, 100% missing-field recall, 100% conflict recall, zero false-positive conflicts, and no label differences. The 20-message exploratory corpus is unlabelled and is not an accuracy evaluation. The live deployment smoke test verifies the Render homepage, health endpoint, example response, and one reply-analysis flow; it does not prove that Render is running the tested branch commit. See the [latest successful CI run](https://github.com/Mansi-rani/BriefReady/actions/runs/52205063664) and [validation notes](docs/user_testing_results.md).

## Demonstration and report

The [Round 3 readiness map and release checklist](docs/round_3_readiness.md) maps the implementation to the judging criteria, separates repository evidence from production verification, and lists the final demo checks.

The [n8n integration guide](docs/n8n_integration_plan.md) describes the implemented server-to-server project event hook and the remaining account-side setup. n8n delivery is optional and never blocks saving a project.

The [illustrated MP4 walkthrough](docs/briefready_walkthrough.mp4) shows the capture, review, question-copy, and reply stages using actual local analysis results. It is a rendered illustration of the workflow. The [Round 2 report](docs/round_2_report.md) records the implementation and validation status. A [task-based usability test protocol](docs/usability_test_protocol.md) is provided; participant sessions must be completed and honestly recorded before claiming usability-study results.

To regenerate the video, install `docs/demo-requirements.txt` into the virtual environment and run `python docs/render_demo.py` from the repository root.

## Architecture

![BriefReady architecture](docs/architecture.png)

The browser posts the message to FastAPI. The configured extractor returns candidate values, tentative markers, and source quotes. Pydantic validates the candidate structure; exact source-span checks, uncertainty checks, negation checks, and reply conflict handling classify candidates. Semantic AI candidates can represent unfamiliar wording and languages, while the offline local extractor remains a deterministic fallback. Project templates identify missing fields and rank questions. Later replies update relevant fields. A human can explicitly review a value in the interface.

The field checks are conservative heuristics. Exact quote matching alone does not establish semantic correctness, and the local pattern set covers a limited vocabulary. Human review remains necessary. The client/project manager stores client records, original requests, the latest reply, the evidence-checked analysis, status, deadline, budget, and an activity log through SQLAlchemy. SQLite is the local default; production deployments should set DATABASE_URL to a managed PostgreSQL database. Workspace endpoints are disabled unless WORKSPACE_API_TOKEN is configured, and the token is kept in memory by the browser UI rather than browser storage. Hosting infrastructure and optional providers may have their own logging or retention practices.

## Deployment

The complete workspace is deployed on Vercel at the live link above. Its API uses automatic extraction selection: Claude when provider secrets are configured, otherwise local extraction. To prepare an updated deployment bundle, run `python deploy/prepare_vercel.py`, then deploy from `.deploy/briefready` with the Vercel CLI. The bundle includes a 60-second function duration setting and serves the frontend and API from the same origin.

The included `render.yaml` defines a backend service using the local extractor by default. Deploy the repository to Render and use the resulting service URL. To host the static frontend on Vercel, use `frontend` as the project directory and copy `docs/vercel.example.json` to `frontend/vercel.json`, replacing the example origin with the actual backend origin. The rewrites keep browser API calls on the frontend origin. Deploy the frontend after updating the URL.

Claude extraction requires a configured provider key and model. The included MP4 is an illustrated walkthrough. A live screen recording can be produced during deployment review.

## Client and project management setup

1. Create a PostgreSQL database with a provider of your choice.
2. In the Render service environment, set `DATABASE_URL` to its PostgreSQL connection URL and set a long random `WORKSPACE_API_TOKEN`. Do not commit either value or paste them into chat.
3. Deploy the branch. The workspace API creates its tables at service startup. Use the Clients & projects panel and enter the token to connect.
4. Analyse a request in Capture, then use **Use the brief from Capture** in Create a project. The project saves the original client text, current reply, and current evidence-checked analysis.
5. Client/project endpoints are protected by `X-Workspace-Token`. Without a server-side token, these endpoints return 503 rather than exposing shared client data.

6. In **Saved projects**, choose a project and select **View selected project history**. The history panel shows creation, status changes, and field-level before/after values returned by the activity API. Refresh the history after making a change to see the latest event.

For a temporary local development database, leave `DATABASE_URL` unset; SQLite writes to `backend/briefready.db`. Do not use the ephemeral Render filesystem as production persistence.

### n8n connection

1. In n8n, create a workflow with a **Webhook** node using POST.
2. Configure Header Auth to expect the header `X-BriefReady-Secret` and a secret value of your choice. Use the same value in Render's `N8N_BRIEFREADY_WEBHOOK_SECRET`.
3. Set the webhook response to return HTTP 200 for accepted events. Activate the workflow and copy its **Production URL**.
4. Set Render's `N8N_BRIEFREADY_WEBHOOK_URL` to that URL and redeploy/restart the service.
5. Create a project or change its status. The webhook receives `project.created` or `project.updated`, project/client IDs, project title/type/status, deadline, budget, and separate confirmed/missing requirement lists. Use only confirmed requirements to create tasks; keep missing requirements as clarification items.

If n8n is not configured or delivery fails, the project remains saved and BriefReady reports the automation status. The current webhook delivery is synchronous with a five-second timeout; it is not a durable queue and failed deliveries need manual retry after checking the n8n execution log. Never put the webhook URL or shared secret in frontend JavaScript.

## Repository layout

```text
backend/app/              FastAPI routes, schemas, extraction and evidence rules
backend/tests/            API tests, extraction tests, 20 labelled cases and benchmark
frontend/                 Static HTML, CSS and JavaScript workspace
docs/                     Architecture diagram and validation notes
render.yaml               Example Render service definition
```

MIT licensed. See [LICENSE](LICENSE).
