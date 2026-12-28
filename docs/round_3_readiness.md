# BriefReady Round 3 readiness and delivery plan

This document maps the existing implementation to the Round 3 judging criteria. It distinguishes repository evidence from work that still needs a live deployment check. It is not a claim that every item has been verified in production.

## Product summary

BriefReady turns an unstructured client request into an editable, evidence-linked project brief. The browser sends analysis requests to the FastAPI API. The application groups required fields into confirmed, unclear, and missing states, presents supporting source evidence, prepares clarification questions, accepts client replies, and records changes.

The current workspace is a three-part interface (Capture, Review, Clarify/client reply) plus a local Clients & projects panel, rather than six separately routed screens. The client/project panel stores data in browser localStorage and supports JSON backup/restore. The active frontend does not require SQL, a workspace token, or n8n.

## Judging criteria evidence map

| Criterion | Existing evidence | Remaining proof or work |
| --- | --- | --- |
| Completeness (25) | FastAPI routes for analysis, review, health, and example; evidence-aware requirements; clarification questions; reply history; change history; copy actions; print-ready PDF export. | Run the complete workflow against the deployed URL using a fresh request and at least one reply. Confirm the exported PDF contains the current—not stale—analysis. |
| Three improvements (20) | Adversarial extraction cases; conservative evidence checks and reviewed-evidence validation; reply conflict resolution and change history; browser regression and smoke tests. | Prepare a short before/after demonstration for each improvement. Use the same fixed inputs and show the corresponding tests. |
| Reliability (20) | CI coverage on Python 3.12 and 3.13; API and extraction tests; browser extractor regression; PDF report-content checks; mobile browser smoke test; frontend handling for API errors and stale source text. | Verify the currently deployed build SHA, API health, offline/error recovery, and PDF output. CI success for a branch is not proof that the production deployment runs that commit. |
| Usability (20) | Responsive workspace; source-linked evidence; status grouping; copyable questions; opt-in local brief save; local client/project records; timestamped project history; JSON backup/restore; keyboard skip link and accessible status announcements. | Conduct genuine first-time-user sessions using the usability test protocol. Record issues and changes; do not invent participant feedback. |
| Documentation and roadmap (15) | README, architecture, Round 2 report, benchmark definitions, validation notes, and usability protocol. | Use the release checklist below; record actual deployment and user-test outcomes before submission. |

## Three improvements to demonstrate

### 1. More robust requirement extraction

Demonstrate extraction on ordinary and adversarial requests, including incomplete phrasing, tentative language, negation, conflicting dates or budgets, and multiple deliverables. The labelled local benchmark currently contains 21 cases (10 ordinary and 11 adversarial). Its documented results are limited to that curated dataset and the deterministic local extractor.

### 2. Stronger evidence and uncertainty handling

Show that a requirement is not confirmed merely because a related word appears. Demonstrate exact source evidence, tentative or negated statements, missing fields, and reviewed edits that require supporting client evidence. Show that previous evidence remains available after a client reply resolves a conflict.

### 3. A safer reply and recovery workflow

Demonstrate a client reply resolving one or more conflicts without erasing the original request. Show the updated value, status, and evidence history. Also demonstrate a failed API request, the visible error, and a successful retry. Do not present a cached example as a live analysis.

## Release verification checklist

Complete these checks against the deployed application immediately before submission:

- [ ] Open the deployed workspace in a private/incognito browser window.
- [ ] Create a client and project without configuring SQL, a workspace token, or n8n.
- [ ] Record the deployed frontend URL, backend URL, and health response, including build commit.
- [ ] Confirm whether the active extraction engine is local or Claude; describe it accurately in the demo.
- [ ] Submit a new client request (not the cached example) containing a confirmed deliverable, a missing budget, and conflicting deadlines.
- [ ] Verify each confirmed field has relevant source evidence and the conflicting deadline is not silently confirmed.
- [ ] Copy the generated clarification questions.
- [ ] Submit a client reply that resolves the deadline and budget.
- [ ] Verify the updated values, active evidence, and earlier evidence history.
- [ ] Change the original message after analysis and confirm the stale-result warning disables outdated export.
- [ ] Export the brief and inspect the generated PDF for source text, statuses, evidence, questions, reply, and change history.
- [ ] Test a temporarily unavailable API or invalid request and confirm the interface does not show a false success state.
- [ ] Repeat the primary flow at a narrow mobile viewport and using keyboard navigation.
- [ ] Create a client without entering a workspace token or configuring a database.
- [ ] Create a project from a freshly analysed request.
- [ ] Change the project status and update it with a revised brief; open **View selected project history** and verify each event and before/after value.
- [ ] Refresh the page and confirm the client/project data and history remain available in the same browser.
- [ ] Export a JSON backup, then import it in a clean browser profile and verify the client/project records are restored.
- [ ] Confirm the UI makes the local-only, single-device storage limitation clear.
- [ ] Save screenshots or a short screen recording of the actual deployed build. Label any local or simulated walkthrough clearly.

## Documentation and evidence to submit

- Repository URL and exact commit SHA used for the submission.
- Deployed frontend and API URLs.
- Architecture diagram and explanation of extraction modes.
- Exact test command, CI run URL, and test results for the submitted commit.
- Benchmark dataset size, definitions, results, and limitations.
- Screenshots or recording of the deployed end-to-end workflow.
- Three improvement demonstrations mapped to the judging criteria.
- Known limitations, including limited local-language vocabulary, no live provider verification unless actually completed, and no completed participant study unless sessions are conducted.

## Roadmap

### Before submission
1. Verify production deployment SHA and health response.
2. Complete the release verification checklist.
3. Fix any reproduced high-severity defects and rerun CI.
4. Capture a real deployed workflow demonstration.
5. Complete and honestly report first-time-user sessions if time and consent permit.

### After the competition
1. Expand the independently labelled dataset across languages, domains, and more adversarial cases.
2. Evaluate semantic-provider accuracy and latency separately from local extraction.
3. Replace browser-only storage with authenticated server-side persistence, roles, and per-workspace access before offering multi-tenant SaaS.
4. Add server-side rate limiting and provider spend controls before enabling paid AI at public scale.
5. Run broader accessibility and usability evaluations.

## Known limitations and honesty notes
- The current frontend does not use n8n. A legacy optional server-side webhook module remains in the backend but is not part of the demonstrated workflow.


- The local extractor is deterministic and vocabulary-limited; it is not equivalent to a general-purpose semantic AI model.
- A configured provider key and model are required for live Claude extraction. A simulated adapter test is not a live provider test.
- The documented request counter is process-local, resets on restart, and is not a global billing limit.
- The current client/project UI stores data in browser localStorage. It is device-specific and is not secure shared storage. The backend still contains legacy SQL workspace endpoints, but the current frontend does not call them. Do not claim cross-device synchronization.
- The labelled benchmark is small and curated. It does not establish production-wide accuracy.
- The usability protocol is a plan. No participant sessions or time-saving study should be claimed until they have actually happened.
- A successful CI run validates the tested commit and test environment; it does not prove the currently deployed website is running that commit.
