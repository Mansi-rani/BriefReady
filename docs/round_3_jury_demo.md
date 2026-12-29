# BriefReady — Round 3 Jury Demo Guide

Team: QUBIT  
Purpose: Demonstrate the complete discovery workflow in approximately 3–4 minutes.

## Demo objective

Show that BriefReady does more than summarise a client message: it separates evidence-backed requirements from uncertainty, identifies conflicts, asks useful questions, and updates the brief when the client replies.

## Before the jury arrives

- Open the deployed frontend in a fresh browser tab.
- Confirm the page loads and the API is reachable.
- Use fictional client information only.
- Keep the original request visible during review.
- Do not claim a test passed unless the current run or visible result supports it.

## Live walkthrough

### 1. Capture the request

Paste this fictional request:

> We need a website for our neighbourhood bakery called Sunrise Oven. It should show our products and let customers contact us. We need it ready in 10 days, although our earlier discussion said three weeks. We have not finalised the budget. We want it to work well on phones.

Explain: the original client wording is retained so extracted requirements can be checked against the source.

### 2. Review the extracted requirements

Point out the evidence and status for each field.

- Website and mobile-friendly experience: show the source evidence and the status assigned by the application.
- Deadline: point out the two different timeframes and show that the conflict is surfaced as unclear, if returned by the live application.
- Budget: show it as missing or unresolved, consistent with the live result.

Say: “A plausible guess is not the same as a confirmed requirement. The status should follow the evidence.”

### 3. Clarify

Show the generated questions. Highlight questions that resolve the deadline conflict and ask for the budget.

Explain that unanswered or conflicting details remain visible rather than being silently filled in.

### 4. Process a client reply

Paste a fictional reply such as:

> Please use the three-week timeline. Our budget is still being discussed, so leave it open for now.

Re-analyse and show the deadline update, the budget remaining unresolved, and any available previous-value/evidence history.

Explain: “The follow-up is interpreted in the context of the original request, so the brief can evolve without losing the earlier conversation.”

### 5. Close with the brief

Show the structured brief and export/copy action. If time permits, open the exported file and confirm it is readable.

## Technical explanation (30 seconds)

- Frontend: HTML, CSS and JavaScript, deployed on Vercel.
- API: Python, FastAPI, Uvicorn and Pydantic, deployed on Render.
- Extraction: configured Gemini provider with the application's available fallback path.
- Validation: evidence checks and uncertainty/conflict handling.
- Persistence: SQLAlchemy with PostgreSQL in the deployed demo workspace.

## Likely jury questions

**How do you avoid hallucinated requirements?**  
The system validates extracted fields against source evidence and should not mark unsupported assumptions as confirmed. Explain the limits of the current checks honestly.

**What if the client gives conflicting information?**  
Conflicting values are surfaced as unclear and routed into clarification rather than silently selecting one.

**What happens when the client replies?**  
The reply is analysed with earlier context; changed fields and prior evidence/history are retained where supported by the workflow.

**Does it work for every kind of project?**  
It is designed as a general-purpose request analysis workflow, but its accuracy is not proven for every domain or message style. The labelled local benchmark is small and does not establish provider-wide accuracy.

**What happens if the AI provider is unavailable?**  
Describe the configured fallback path accurately. The deterministic local extractor is more limited than a general AI provider; do not promise equivalent results.

**What are the current limitations?**  
The demo workspace uses shared public demo records, local device saving is not encrypted or synced, backup import is unavailable, n8n is not configured, and no formal participant usability study has been completed.

## Presentation discipline

- Demonstrate the real deployed result; do not narrate a feature that is not visible.
- Do not call the 21-case local benchmark a general AI accuracy score.
- Do not claim production readiness or measured time savings without evidence.
- If a live request fails, state what happened and use the documented test evidence; do not present a fabricated success.
- Keep the explanation centred on the core value: evidence, uncertainty, clarification, and traceable updates.
