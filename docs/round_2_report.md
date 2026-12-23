# BriefReady Round 2 Report

## Product and workflow

BriefReady helps a project manager turn a client message into an editable brief before estimating or committing to work. The workspace preserves the original message and displays evidence alongside each extracted requirement.

1. Paste the original message and select Web, Mobile, or Branding.
2. Review the source and the extracted candidates side by side.
3. Inspect confirmed, unclear, and missing fields. Conflicting dates, budgets, deliverables, features, and scope are flagged for clarification.
4. Review or edit the draft and its required-field readiness count. An edit needs supporting client evidence to be confirmed.
5. Copy prioritized questions for the client.
6. Paste a reply to update the brief. Changed values are highlighted, earlier evidence remains available, and the change history records status and value changes.

The example bakery request begins with two of seven fields confirmed. The launch windows conflict, the style needs a reference, and budget, content ownership, and page count are missing.

## Technical architecture

![System architecture](architecture.png)

The browser uses static HTML, CSS, and JavaScript. FastAPI handles the analysis route and serves the frontend locally. Pydantic validates requests and candidate responses. The extraction adapter supports a deterministic local mode and an optional Claude mode.

The evidence pipeline checks that a cited quote occurs in the source, allowing minor punctuation and whitespace differences, checks field-specific support, and applies project templates. The audit flags competing values and missing fields. Optional scope does not affect readiness. The field checks are limited heuristics, so the project manager remains responsible for reviewing the brief.

The service is stateless and has no database. The browser stores no client text by default. A user may explicitly opt in with **Save on this device**; the active workspace (source text, selected template, analysis, reviewed evidence, replies, and change history) is then stored in local storage and restored on the same browser profile and device. **Stop saving** clears the local copy without erasing the active tab. This is not account sync or server-side storage. Browser storage is not encrypted by this application. Claude mode transmits the supplied message to the configured provider. Hosting and provider retention depend on their settings and policies.

| Component | Selection | Role |
| --- | --- | --- |
| Frontend | HTML, CSS, JavaScript | Capture, review, editing, copying, and replies |
| API | Python, FastAPI, Uvicorn | Request handling and local hosting |
| Validation | Pydantic, field rules | Structured output and evidence checks |
| Extraction | Local rules or Claude API | Candidate requirements and quotes |
| Tests | pytest, HTTPX | Route, extraction, and benchmark checks |
| Hosting | Render and Vercel examples | Optional deployment topology |

## Validation

At functional-code commit `0540e75d`, GitHub Actions passed 66 backend tests on both Python 3.12 and Python 3.13, the browser extractor regression test, and the mobile browser end-to-end smoke test. On both Python versions, the 20-case local benchmark reported:

| Metric | Result |
| --- | ---: |
| False-confirmed benchmark cases | 0/20 |
| Missing-field recall | 58/58 |
| Conflict recall | 10/10 |
| Benchmark label disagreements | 0 |

The same run reported zero false-positive conflicts. Mean local processing time was 0.94 ms on Python 3.12 and 1.43 ms on Python 3.13. These results cover a small curated dataset and the deterministic local extraction path; they are not production-wide accuracy claims and exclude HTTP, rendering, and live Claude calls. See [validation notes](user_testing_results.md) for definitions and limitations.

The current branch head at the time of this report update is `57b5aec3bc02195e5bf646c599e19d954ff2f420`. Its GitHub Actions push workflow completed successfully: all four jobs passed (backend tests on Python 3.12 and 3.13, browser extractor regression, and mobile browser end-to-end smoke test). See [the exact workflow run](https://github.com/Mansi-rani/BriefReady/actions/runs/51375494798). This confirms the tested branch commit only; it does not mean the changes are merged into `main` or deployed. Re-run CI after any further code changes.

## Usability testing status

A repeatable [usability test protocol](usability_test_protocol.md) is included for 3–5 first-time users. It provides a fictional client scenario, task-based observations, consent guidance, and a per-session record. **These sessions have not yet been conducted for this build.** The protocol is a plan, not evidence of completed participant testing. No participant count, time-saving figure, or usability outcome is claimed.

## Demonstration and deployment

The [illustrated walkthrough](briefready_walkthrough.mp4) shows the core workflow using local analysis results. The workspace code includes an optional **Save on this device** control. The complete workspace is deployed at [BriefReady on Vercel](https://briefready-puce-one.vercel.app); the currently deployed version must be checked separately against the latest branch before submission. A live screen recording remains to be supplied by the project team. The Claude adapter was tested with a simulated response. A live provider call requires credentials and separate verification.

## Team responsibilities

The supplied Round 1 submission assigns AI and backend work to C M Mansi Rani and frontend and UI/UX work to S Sruthi. It describes shared responsibility for discovery, dataset annotation, integration testing, and documentation.

## Reproduction

Follow the [local setup guide](../README.md) to start the workspace and run the test suite. The benchmark can be rerun with `python -m tests.benchmark` from the `backend` directory.
