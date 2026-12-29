# BriefReady

**Round 3 preview:** [https://briefready-2026-53hag133e-rajputanaqueen040906-3336.vercel.app](https://briefready-2026-53hag133e-rajputanaqueen040906-3336.vercel.app)  
**Render API:** [https://briefready-jrqq.onrender.com](https://briefready-jrqq.onrender.com) · [Health endpoint](https://briefready-jrqq.onrender.com/health)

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

Open the workspace on port 8000 to use the API. The frontend calls its own origin by default. If hosting the frontend separately on Vercel, the tracked `frontend/vercel.json` forwards `/api/*` and the analysis routes to the Render API. Keep that backend URL current when changing services.

The default **auto** mode tries configured semantic providers in this order: Gemini, Groq, then Claude. If a provider is unavailable, rate-limited, or returns invalid output, the next configured provider is tried; if all fail or none are configured, BriefReady uses the deterministic **local** extractor. The API response reports the engine actually used, and `/health` lists configured provider names without exposing keys. Local mode works without credentials but only recognises a limited vocabulary. Select **Load example**, edit the message, and choose **Analyse request**. Select a source quote to locate its original wording. Use **Edit** to supply a value and supporting client quote. Edits without valid evidence remain unclear. Copy questions or paste a reply to update the brief and view its change history. BriefReady does not store client text by default. Users may explicitly choose **Save on this device** to store and restore a workspace in the current browser profile; it is not synced to an account or uploaded to the server. Choosing **Stop saving** clears the local copy. Browser storage is not encrypted by this application, so do not opt in on a shared device or with sensitive client data.

## Semantic AI extraction

Copy `backend/.env.example` to `backend/.env`. For the free-tier-first setup, set `GEMINI_API_KEY` and `GEMINI_MODEL`; optionally add `GROQ_API_KEY` and `GROQ_MODEL` as the backup. Keep `EXTRACTION_MODE=auto` for Gemini → Groq → optional Claude → LocalExtractor fallback. Gemini and Groq free-tier availability and request limits depend on their current model, account, region, and policies. Claude is optional and may incur API charges. The request counter is process-local and resets when the backend process restarts; it is not a global or daily billing ceiling and can be bypassed by multiple server instances. Configure a provider-side spend limit and platform-level rate limiting before exposing Claude mode publicly. Never commit the API key or paste it into chat; store it as a private environment secret in the deployment platform. Review your data-handling requirements before enabling it.

Set model IDs available to the corresponding provider accounts. The cached example and explicit local mode make no provider calls.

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

The benchmark evaluates 21 labelled web requests using the local extractor (10 ordinary and 11 adversarial cases). The latest verified working-branch CI run (run #1338, commit `bfa1bc78da020e275a74c47617d778d83804833d`) passed 164 backend tests on Python 3.12 and 164 on Python 3.13, plus browser extractor regression, workspace persistence, accessible navigation, mobile browser end-to-end smoke tests, and a live Render deployment smoke test. The 21-case labelled local-extractor benchmark reported zero false-confirmed cases, 100% missing-field recall (60/60), 100% conflict recall (11/11), zero false-positive conflicts, no label differences, and 2.21 ms mean local processing time in the Python 3.12 run. These results apply only to the small curated benchmark and deterministic local extractor; they do not establish semantic-provider or general production accuracy. The 20-message exploratory corpus is unlabelled and is not an accuracy evaluation. The live deployment smoke test checked the Render homepage, health endpoint, example response, and a reply-analysis flow. Its analysis request initially received a transient HTTP 502 but succeeded on retry. The smoke test does not prove that Render is running the tested branch commit. See the [latest successful CI run](https://github.com/Mansi-rani/BriefReady/actions/runs/52304448895) and [validation notes](docs/user_testing_results.md).

## Demonstration and report

The [Round 3 readiness map and release checklist](docs/round_3_readiness.md) maps the implementation to the judging criteria, separates repository evidence from production verification, and lists the final demo checks.

The [n8n integration guide](docs/n8n_integration_plan.md) describes the implemented server-to-server project event hook and the remaining account-side setup. n8n delivery is optional and never blocks saving a project.

The [illustrated MP4 walkthrough](docs/briefready_walkthrough.mp4) shows the capture, review, question-copy, and reply stages using actual local analysis results. It is a rendered illustration of the workflow. The [Round 2 report](docs/round_2_report.md) records the implementation and validation status. A [task-based usability test protocol](docs/usability_test_protocol.md) is provided; participant sessions must be completed and honestly recorded before claiming usability-study results.

To regenerate the video, install `docs/demo-requirements.txt` into the virtual environment and run `python docs/render_demo.py` from the repository root.

## Architecture

![BriefReady architecture](docs/architecture.png)

The Vercel frontend forwards analysis and workspace API requests to the Render FastAPI service. The configured extractor returns candidate values, tentative markers, and source quotes. Pydantic validates the candidate structure; source-span checks, uncertainty checks, negation checks, and reply conflict handling classify candidates. A reply that explicitly replaces an earlier deadline (for example, “one month instead of two weeks”) retires the rejected value while retaining it as inactive evidence history. A clear content-owner reply supersedes an earlier unresolved ownership statement while preserving that earlier statement as inactive history. Semantic AI candidates can represent unfamiliar wording and languages, while the offline local extractor remains a deterministic fallback. Project templates identify missing fields and rank questions. A human can explicitly review a value in the interface.

The field checks are conservative heuristics. Exact quote matching alone does not establish semantic correctness, and the local pattern set covers a limited vocabulary. Human review remains necessary. The Clients & projects panel uses a public demo workspace backed by separate SQL tables. It requires no login, but its records are shared with visitors and are not private: use fictional demonstration data only. Private legacy workspace routes remain token-protected and are isolated from public demo tables. Brief text is not automatically stored in browser localStorage; users may explicitly choose Save on this device. Hosting infrastructure and optional AI providers may have their own logging or retention practices.

## Deployment

The Round 3 frontend preview is deployed on Vercel from the `integrate/final-qubit` branch with `frontend` as the project root. Its tracked `frontend/vercel.json` forwards `/api/*`, `/analyse`, `/review`, `/example`, and `/health` to the Render API at `https://briefready-jrqq.onrender.com`. The Render web service uses the `integrate/final-qubit` branch and the start command documented in `render.yaml`; its health endpoint is `/health`. The Clients & projects panel connects to the public demo API backed by dedicated SQL tables. No login is required, and demo records are shared across visitors. This deployment description documents the configured topology; verify the live build commit and health endpoint after each source update. The API uses the configured auto fallback order: Gemini, Groq, optional Claude, then local extraction. To prepare an updated deployment bundle, run `python deploy/prepare_vercel.py`, then deploy from `.deploy/briefready` with the Vercel CLI when using the bundled same-origin deployment path.

The included `render.yaml` defines a backend service using automatic Gemini → Groq → Claude → local fallback; add provider keys as private Render environment variables. The frontend Vercel project should use `frontend` as its project directory. The tracked `frontend/vercel.json` forwards `/api/*`, `/analyse`, `/review`, `/example`, and `/health` to the configured Render service so the browser can use same-origin requests. Update the backend origin in that file if the Render service changes. `docs/vercel.example.json` is the placeholder template for other deployments.

Gemini and Groq extraction require their respective provider keys and model IDs. Never commit provider keys or paste them into chat; set them as private environment secrets in the deployment platform. The included MP4 is an illustrated walkthrough. A live screen recording can be produced during deployment review.

## Client and project management (public demo workspace)

1. Open **Clients & projects**. No login or workspace token is required.
2. Add a client with a name; email and company are optional.
3. Analyse a client request in Capture. Select **Use the brief from Capture** to prefill a project, or enter the original request manually.
4. Create the project. Its original request, current evidence-checked analysis, status, deadline, budget, and activity history are saved in the public demo database.
5. Change the project status or update it with a revised brief. Use **View selected project history** to inspect timestamped before/after changes.
6. Use **Export backup** to download a JSON copy. Backup import is currently unavailable.

**Privacy limitation:** the public demo workspace is shared. Other visitors may be able to see records entered there, so use fictional data only—never real client names, contact details, or confidential requests. Public demo tables are separate from the legacy private workspace tables, whose API routes still require authentication. The public demo does not trigger n8n automation.

## Repository layout

```text
backend/app/              FastAPI routes, schemas, extraction and evidence rules
backend/tests/            API tests, extraction tests, 20 labelled cases and benchmark
frontend/                 Static HTML, CSS and JavaScript workspace
docs/                     Architecture diagram and validation notes
render.yaml               Example Render service definition
```

MIT licensed. See [LICENSE](LICENSE).
