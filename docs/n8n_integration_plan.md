# n8n integration plan

## Goal

Add an optional n8n-assisted question-suggestion workflow to BriefReady without replacing its FastAPI extraction, evidence verification, or reply-history logic.

The existing local extractor must remain the reliable default. A missing, slow, or unavailable n8n workflow must never turn a failed analysis into a success-looking result.

## Intended request flow

1. The browser submits the original client message to the existing FastAPI `/analyse` endpoint.
2. FastAPI runs its current deterministic extraction and evidence audit.
3. Only unresolved fields may be sent to the optional n8n workflow for question wording suggestions.
4. FastAPI accepts suggestions only for fields that its own evidence audit has already marked unresolved.
5. FastAPI returns the normal `AnalyseResponse` schema. The browser continues to render the same Confirmed / Unclear / Missing workflow.
6. If n8n is unavailable or returns invalid data, FastAPI keeps the rule-generated clarification questions and records a safe diagnostic; it does not fabricate an AI result.

## Webhook contract (planned)

### Incoming JSON

```json
{
  "request_id": "server-generated-id",
  "project_type": "web",
  "client_text": "Original client message",
  "unresolved_fields": [
    {
      "field": "budget",
      "label": "Budget",
      "status": "missing",
      "reason": "No budget amount was provided"
    }
  ]
}
```

Send only the minimum text needed for the requested task. Do not send browser storage, account details, or unrelated project history.

### Expected JSON response

```json
{
  "questions": [
    {
      "field": "budget",
      "text": "What budget range has been approved?"
    }
  ]
}
```

The backend must validate field names, question lengths, response size, and that every returned field belongs to the unresolved-field allowlist. A workflow response must never set a requirement status or provide evidence.

## n8n workflow outline

1. Webhook (POST) receives the payload.
2. Validate required properties and reject malformed requests.
3. Generate one concise clarification question per unresolved field.
4. Validate the generated JSON structure.
5. Respond to Webhook with the JSON response.

For the first test, use a fixed sample response before adding any AI node. This verifies transport and response handling separately from model quality.

## Security and reliability requirements

- Keep the webhook URL and any shared secret in server-side environment variables; never put secrets in frontend JavaScript or a public repository.
- Before production use, enable authentication (for example, a shared header secret) and verify it in FastAPI.
- Use HTTPS, request timeouts, bounded retries, and response-size limits.
- Do not log full client messages or webhook secrets.
- Do not let n8n mark fields Confirmed, change evidence, or overwrite the original client message.
- Preserve local/rule-based questions as fallback when n8n times out or returns invalid JSON.
- Do not activate the production workflow until the test webhook has passed valid, malformed, and timeout tests.
- Do not send real client messages during initial tests; use synthetic examples.

## Acceptance checks

- A valid sample request receives a valid JSON response.
- Missing or malformed fields are rejected safely.
- Unexpected fields and invented field names are ignored or rejected.
- A suggestion for an already-confirmed field is rejected.
- A timeout or unavailable n8n workflow preserves the existing BriefReady response.
- The normal /analyse, /review, reply-history, evidence, and PDF workflows continue to pass their existing tests.
- The public application never exposes the n8n credential or webhook authentication secret.

## Current status

This document is an implementation plan, not a claim that n8n is connected. The production application remains on its existing FastAPI workflow until the integration is implemented, tested, and deployed.
