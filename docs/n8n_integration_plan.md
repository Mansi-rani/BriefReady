# n8n project automation integration

## Implemented connection

BriefReady's FastAPI server can send project lifecycle events to an n8n webhook. The integration is optional: project records are committed to the database before webhook delivery, and an n8n outage does not make a saved project appear to fail.

The server reads these environment variables:

- `N8N_BRIEFREADY_WEBHOOK_URL`: n8n Production Webhook URL.
- `N8N_BRIEFREADY_WEBHOOK_SECRET`: shared secret sent in `X-BriefReady-Secret`.

The webhook call uses HTTPS, a five-second timeout, and a small JSON payload. Credentials remain server-side. Do not put either value in frontend files or source control.

## Webhook event contract

A project create sends `event: "project.created"`; a project update sends `event: "project.updated"`.

Example payload:

```json
{
  "event": "project.created",
  "project_id": "server-generated-id",
  "client_id": "server-generated-id",
  "client_name": "Example client",
  "project_title": "Bakery ordering website",
  "project_type": "web",
  "status": "discovery",
  "deadline": "",
  "budget": "",
  "confirmed_requirements": [
    {"field": "core_features", "label": "Core features", "value": "Browse cakes; place orders"}
  ],
  "missing_requirements": [
    {"field": "budget", "label": "Budget"}
  ]
}
```

An update also includes `changed_fields`. Confirmed and missing requirement arrays come from the stored evidence-checked analysis. n8n must not promote a missing or unclear requirement to confirmed.

## Configure n8n Cloud

1. Create a workflow and add a **Webhook** trigger.
2. Set HTTP Method to POST and choose a unique path.
3. Set Authentication to Header Auth. Configure the header name as `X-BriefReady-Secret` and the value as the same secret used in Render.
4. Use the Production URL, not the temporary test URL.
5. Add an IF/Switch node on `event`. For `project.created`, create/update a project record; for `project.updated`, update its status and activity.
6. Create tasks only by iterating `confirmed_requirements`. Keep `missing_requirements` as clarification tasks, never implementation tasks.
7. Return a successful 2xx response after accepting the event. Activate the workflow.
8. In Render, set `N8N_BRIEFREADY_WEBHOOK_URL` and `N8N_BRIEFREADY_WEBHOOK_SECRET`, then restart/redeploy the service.

## Delivery and safety behaviour

- BriefReady saves the database record before calling n8n.
- The webhook call has a five-second timeout. n8n failure does not roll back the saved client/project.
- The UI reports whether the webhook was not configured, accepted, or failed.
- Delivery is currently synchronous and is not a durable queue. If it fails, inspect the n8n execution log and retry the corresponding action manually after the service is healthy.
- Never send credentials to the browser, log the shared secret, or let an n8n-generated value change BriefReady's evidence statuses.
- Test with synthetic client data before using real client information.

## Remaining production work

- Add a durable outbox and bounded background retry policy before relying on automation for critical deadlines or task creation.
- Add user accounts/roles and per-workspace authorization before offering this as a multi-tenant SaaS. The current shared workspace token protects the management API but is not a multi-user identity system.
- Add a richer administrator-facing automation delivery log with per-attempt timestamps and error categories. A manual retry action is now available in the Clients & projects panel.
- Validate webhook TLS and endpoint configuration in the deployed environment.

This document distinguishes the implemented webhook sender from the n8n workflow, which still needs to be created and configured in the user's n8n account.
