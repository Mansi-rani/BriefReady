# BriefReady Round 2 Report

## Product summary

BriefReady converts an unstructured client request into an editable project brief. It preserves the client's original message and organizes extracted requirements into **Confirmed**, **Unclear**, and **Missing** groups. Each candidate is checked against source evidence so uncertainty and conflicts can be reviewed before a team estimates or commits to work.

Supported project types are web, mobile, branding, software, business, and other/general requests.

## End-to-end workflow

1. **Capture:** choose a project type and paste the original client message.
2. **Analyse:** send the request to the FastAPI `/analyse` endpoint.
3. **Review:** inspect confirmed, unclear, and missing requirements, their evidence, readiness summary, and source-linked quotes.
4. **Clarify:** copy the prioritized questions generated for unresolved fields.
5. **Update:** paste a client reply and re-analyse. Changed fields are highlighted and earlier evidence is retained in the history.
6. **Export:** copy the brief or create a print-ready PDF report.

The interface keeps the original message visible. If the source changes after analysis, the result is marked stale and actions that would export or reuse stale analysis are disabled. API failures are surfaced rather than presented as successful analysis.

## Three key improvements

### 1. Evidence-based requirement classification

The analysis pipeline validates structured extractor output, checks that evidence quotes correspond to the supplied source, applies field-specific support and uncertainty checks, and avoids confirming tentative or unsupported values. Reviewed edits require supporting client evidence before they can be treated as confirmed.

### 2. Conflict detection and clarification

Competing values such as inconsistent deadlines or budgets are surfaced as unclear rather than silently choosing one. Missing and unclear fields are used to generate prioritized client questions.

### 3. Follow-up reply processing

The user can provide a client reply and re-run analysis with the original request and prior replies. The brief highlights changed fields and preserves the earlier evidence and change history so a reviewer can see how a decision was resolved.

## Technical architecture

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Frontend | HTML, CSS, JavaScript | Capture, review, editing, questions, reply loop, and export |
| API | Python, FastAPI, Uvicorn | `/analyse`, `/review`, `/example`, `/health`, and workspace routes |
| Schemas | Pydantic | Validate incoming requests and structured responses |
| Extraction | Gemini, Groq, optional Claude, deterministic local fallback | Produce candidate requirements and source quotations |
| Evidence audit | Field rules and quote checks | Classify evidence, uncertainty, conflicts, and missing fields |
| Persistence | SQLAlchemy with SQLite by default or PostgreSQL via `DATABASE_URL` | Store public demo clients, projects, and activity history |
| Testing | pytest, HTTPX, Node-based frontend checks, CI | API, extraction, browser, accessibility, and regression checks |
| Hosting | Vercel frontend and Render API | Public web delivery and backend API |

The frontend's Vercel rewrite configuration forwards API and analysis requests to the Render service. The public demo workspace uses dedicated `demo_*` SQL tables and is separate from legacy token-protected workspace tables. Public demo records are visible to visitors; use fictional demonstration information only. The active brief can separately be saved by explicit user opt-in in the current browser. This is device-local storage, not account sync.

## Reliability and validation

### Automated tests

The team reported **168 backend tests passing locally** on the working branch before the latest frontend retry change. A prior documented CI run (#1338, commit `bfa1bc78da020e275a74c47617d778d83804833d`) passed 164 backend tests on Python 3.12 and 164 on Python 3.13, along with browser extractor regression, workspace persistence, accessibility, mobile browser smoke, and Render smoke checks.

The 21-case labelled benchmark reported zero false-confirmed cases, 60/60 missing-field recall, 11/11 conflict recall, zero false-positive conflicts, and 2.21 ms mean local processing time in that CI run. These results apply only to the curated benchmark and deterministic local extractor. They are not a production-wide accuracy claim and do not measure semantic-provider accuracy.

### Production verification status

The frontend deployment is available at [https://briefready-2026.vercel.app](https://briefready-2026.vercel.app). The Render API is configured at [https://briefready-jrqq.onrender.com](https://briefready-jrqq.onrender.com).

**Important release limitation:** the team observed HTTP 502 from the Render health endpoint during the latest deployment troubleshooting. Render logs showed Uvicorn startup completing, but that log excerpt alone does not prove the API remained reachable. Production health, deployed commit SHA, fresh-request analysis, client-reply analysis, and PDF export must be rechecked after the latest deployment before claiming the full production workflow is verified.

The frontend now retries transient 502/503/504 failures for safe workspace read requests only. It does not automatically retry create or update requests, avoiding accidental duplicate records. This improves recovery from transient proxy or cold-start failures; it does not fix a persistent backend outage.

## Accessibility and usability

The interface includes responsive layouts, keyboard navigation support, visible focus treatment, and screen-reader status announcements. It provides loading states, stale-result warnings, and visible API error handling.

A usability test protocol is available in [usability_test_protocol.md](usability_test_protocol.md). **Do not claim participant testing has been completed** unless sessions are actually run and recorded with consent. The illustrated walkthrough is not a live production recording.

## Known limitations

- The deterministic local extractor has limited vocabulary coverage; semantic extraction depends on configured provider credentials and provider availability.
- The benchmark is small and curated. It does not establish general production accuracy.
- Public demo workspace records are shared with visitors. Use fictional data only.
- Opt-in browser saving is local to one browser profile and is not encrypted by this application or synchronized across devices.
- A successful CI run validates the tested commit and test environment, not the currently deployed Render build.
- A transient retry can recover a temporary 502, but persistent 502 errors require backend/deployment diagnosis.
- No completed usability study or production-wide accuracy claim is made.

## Demonstration checklist

Before the jury demo, verify each item against the currently deployed URL:

- [ ] `/health` returns HTTP 200 and the expected build commit.
- [ ] A fresh, non-example client request completes analysis.
- [ ] Confirmed fields show relevant evidence quotes.
- [ ] Missing budget remains Missing when no budget is provided.
- [ ] Conflicting deadlines remain Unclear and produce a clarification question.
- [ ] A client reply resolves a conflict and updates the brief with new evidence.
- [ ] The original request and earlier evidence remain available.
- [ ] Copy and PDF export contain the current, non-stale analysis.
- [ ] Public demo client/project creation and history work with fictional data.
- [ ] The interface is checked at a narrow mobile viewport.
- [ ] A failed API request shows an error and does not display a false successful result.
- [ ] A real deployed workflow is captured in screenshots or a screen recording.

## Team contribution statement

Use the team's actual work records when completing the final submission. The Round 1 plan described backend/AI work and frontend/UI work as separate responsibilities, with shared discovery, integration, testing, and documentation. Each teammate should review and be prepared to explain the work attributed to them. Do not attribute code commits or testing to a teammate unless they actually completed or reviewed that work.

## Reproduction

Follow the [README setup instructions](../README.md). Run the backend test suite from the repository's documented backend environment and retain the exact command, commit SHA, and test output for the submitted build.
