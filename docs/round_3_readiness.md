# BriefReady Round 3 readiness and delivery plan

This document separates implementation evidence from live-production checks. A passing test or CI run does not by itself prove that the deployed service runs the tested commit.

## Product summary

BriefReady converts unstructured client messages into editable, evidence-linked project briefs. FastAPI analysis groups requirements into confirmed, unclear, and missing states, preserves source quotations, generates clarification questions, accepts client replies, and records changed values and evidence history.

The interface has Capture, Review, and Clarify/client-reply areas, plus a Clients & projects panel. The panel uses the Render-backed public demo API and dedicated SQL demo tables; no login or workspace token is required. Demo records are shared with visitors and must be fictional. The brief itself is not automatically saved in browser storage; **Save on this device** is an explicit, opt-in local save.

## Judging criteria evidence map

| Criterion | Implementation evidence | Remaining proof |
| --- | --- | --- |
| Completeness | Analysis and review API; evidence-linked statuses; clarification questions; client reply loop; change history; copy actions; print-ready PDF; client/project creation and history. | Complete a fresh end-to-end flow on the deployed URL and inspect its exported PDF. |
| Three improvements | Adversarial extraction handling; conservative evidence and uncertainty checks; reply conflict resolution with preserved history; API error and retry handling. | Demonstrate each improvement with the same input before/after and the corresponding test. |
| Reliability | Backend regression suite; Python 3.12/3.13 CI matrix; frontend regression, accessibility, workspace persistence and mobile Playwright checks; live Render smoke-test job. | Verify deployed frontend and backend build identity, API health, fresh analysis, reply update and PDF. |
| Usability | Responsive interface, source-linked evidence, grouped statuses, copyable questions, opt-in local save, public demo client/project workflow, timestamped project history. | Conduct real first-time-user sessions if possible; do not invent participant feedback. |
| Documentation and roadmap | README, architecture, API notes, Round 2 report, benchmark notes, usability protocol and this readiness map. | Submit exact deployed URLs/commit and honest validation evidence. |

## Three improvements to demonstrate

### 1. More robust requirement extraction
Use ordinary and adversarial requests: incomplete phrasing, tentative language, negation, conflicting dates or budgets, and multiple deliverables. The labelled local benchmark has 21 cases (10 ordinary, 11 adversarial). Its results apply only to that curated dataset and deterministic local extractor, not general production accuracy.

### 2. Stronger evidence and uncertainty handling
Show that a keyword alone does not make a requirement confirmed. Demonstrate exact source quotations, tentative/negated statements, missing fields, and reviewed edits that require matching client evidence. Show that a reply explicitly replacing an earlier deadline (such as “one month instead of two weeks”) leaves the rejected deadline in inactive history and confirms the replacement. Show that a clear reply assigning content and asset responsibilities resolves an earlier uncertain ownership statement while retaining the earlier statement as inactive history.

### 3. Safer reply and recovery workflow
Demonstrate a reply changing the value/status while retaining the original request and earlier evidence. Also demonstrate a visible API failure followed by a successful retry; do not present cached example data as a live analysis.

## Release verification checklist

Complete these against the deployed application immediately before submission:

- [ ] Open the deployed workspace in a private/incognito browser window.
- [ ] Record the Vercel preview URL (`https://briefready-2026-dtg6c3dsj-rajputanaqueen040906-3336.vercel.app`), Render API URL (`https://briefready-jrqq.onrender.com`), health response, active extraction engine and deployed build commit. Recheck these after any new commit.
- [ ] Submit a fresh request (not the cached example) with one explicit deliverable, an omitted budget and conflicting deadlines.
- [ ] Confirm every confirmed field has relevant source evidence and the deadline conflict is not silently confirmed.
- [ ] Copy the generated clarification questions.
- [ ] Submit a client reply resolving the deadline and budget; verify the replacement is confirmed, the rejected value is inactive, and the original evidence remains in history. Also reply to an uncertain content-owner field and verify the new responsibility is confirmed with the earlier uncertainty retained as inactive history.
- [ ] Edit the original request after analysis; verify stale-result handling prevents exporting outdated analysis.
- [ ] Export the brief and inspect the PDF for original text, statuses, evidence, questions, reply and change history.
- [ ] Trigger an invalid request or temporary API failure; verify the interface shows an error rather than a false success.
- [ ] Repeat the primary workflow at a narrow mobile viewport and with keyboard navigation.
- [ ] Create a fictional demo client without a login or workspace token.
- [ ] Create a project from a fresh brief, change its status, update its brief, and inspect timestamped before/after history.
- [ ] Refresh and confirm demo client/project records remain available from the server.
- [ ] Export a JSON demo-workspace backup and inspect its contents. **Backup import is currently unavailable**; do not claim restore/import works.
- [ ] Confirm the public-demo privacy warning is visible and use fictional data only.
- [ ] Capture screenshots or a recording of the actual deployed build. Clearly label any local or simulated walkthrough.

## Documentation and evidence to submit

- Repository URL and exact source commit SHA.
- Deployed frontend and API URLs, health response and deployed build identity.
- Architecture and extraction-mode explanation.
- CI run URL, test commands and results for the submitted commit.
- Benchmark size, definitions, results and limitations.
- Actual deployed screenshots or recording.
- Three improvement demonstrations mapped to the judging criteria.
- Known limitations and genuine user-testing outcomes, if any.

## Roadmap

### Before submission
1. Verify production deployment SHA and health response.
2. Complete the release checklist, prioritising fresh analysis, reply, demo client/project flow and PDF.
3. Fix reproduced high-severity defects and rerun CI.
4. Capture a real deployed workflow demonstration.
5. Record any user feedback only if sessions actually occurred.

### After the competition
1. Expand the independently labelled dataset across languages, domains and adversarial cases.
2. Evaluate semantic-provider accuracy and latency separately from local extraction.
3. Add authenticated, private, per-workspace persistence before offering multi-tenant use.
4. Add server-side rate limits and provider spend controls before public paid-AI use.
5. Complete broader accessibility and usability evaluations.

## Known limitations and honesty notes

- The Vercel frontend forwards analysis and workspace requests to the Render FastAPI service. The Clients & projects panel uses the public demo API backed by dedicated SQL tables. Its records are shared with visitors; never enter real client details or confidential data.
- The current demo backup can be exported as JSON, but import is unavailable.
- The brief's **Save on this device** option is browser-local and opt-in; it is not account sync or secure shared storage.
- n8n is not part of the demonstrated frontend workflow. The legacy optional webhook module is not evidence of a configured n8n integration.
- Semantic extraction depends on configured providers. The auto fallback order is Gemini, Groq, optional Claude, then deterministic local extraction. Report the engine actually returned by the live API.
- The local extractor is deterministic and vocabulary-limited. Exact quote matching and conservative heuristics do not prove semantic correctness; human review remains important.
- The labelled benchmark is small and curated and does not establish production-wide accuracy.
- The usability protocol is a plan. Do not claim participant sessions or measured time savings until they have happened.
- CI success validates the tested commit and environment; it does not prove that production runs that commit.
