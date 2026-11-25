# OneCore AI execution worker

OneCore AI agent actions execute only after an administrator approves an agent run. The API rechecks the approving actor, active organisation membership, organisation status, AI entitlement, current permissions and each action's read-after-write result. The API owns the database queue and uses row locking with `SKIP LOCKED`; both the embedded poller and the optional external worker call the same authenticated HTTP tick endpoint and have no direct database connection. The current Render service inventory does not include a dedicated AI background worker, so the no-cost `embedded` mode remains the default.

## Recommended Render deployment

Deploy the API-mediated HTTP polling process as a **Background Worker** from the same repository and release commit as the API.

- Start command: `python -m app.workers.onecore_ai_agent_worker`.
- Required environment: `ONECORE_AI_WORKER_TOKEN` (linked from the API service) and `ONECORE_AI_WORKER_API_URL` (the existing API's HTTPS origin).
- Optional environment: `LOG_LEVEL=INFO`.
- Do **not** configure `DATABASE_URL`, `ALEMBIC_DATABASE_URL`, database usernames/passwords, Supabase credentials, AI provider keys, or user-token signing secrets on this worker.
- Set `ONECORE_AI_WORKER_MODE=external` on the API service only after the dedicated worker is actually deployed and verified in the same Render project; this disables embedded polling. Until then, leave the default `embedded` mode in place. Keep `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` until staging acceptance and explicit production rollout approval.

The worker only POSTs to `/api/v1/ai-platform/internal/agent-worker/tick` over authenticated HTTPS. The API owns queue claims, database transactions, tenant and branch context, authorization, provider credentials, action execution and audit records. The worker has no database connection. Store the high-entropy shared token only in Render's secret environment, never expose it to browsers, and rotate it after suspected disclosure. The worker handles SIGTERM/SIGINT, logs job identifiers/status without payloads, and retries transient HTTP failures with bounded backoff.

## Current no-cost execution mode

The existing Render API service can run the authenticated HTTP poller in its own lifespan loop using `ONECORE_AI_WORKER_MODE=embedded` (the default). This avoids creating a new paid Render worker while preserving the API-only database boundary. It is a temporary capacity-limited mode: use the dedicated Background Worker topology above when the service is approved and provisioned. Do not set `external` while the external worker is absent, or approved jobs will remain queued.

## Internal tick endpoint

`POST /api/v1/ai-platform/internal/agent-worker/tick` requires `X-OneCore-AI-Worker-Token`. Invalid/missing tokens return 404. The endpoint is intended for protected operational checks, not browser use. Do not publish the token or configure a public scheduler that stores it in a client.

## Acceptance checks

1. Deploy the API and HTTP polling worker from the same reviewed commit to an isolated staging environment.
2. Inspect the worker environment and confirm it contains only the API URL, shared worker token and non-secret process settings—no database or AI provider credentials.
3. Verify the worker polls the authenticated API endpoint successfully; an invalid or missing token must receive 404.
4. Create an agent run, approve it through the organisation workflow, and observe the API-owned job move queued → running → completed.
5. Confirm the API records the verified result and tenant-scoped audit event. Repeat with revoked membership, disabled organisation, missing entitlement and insufficient permission; each must fail closed without performing the action.
6. Test worker restart/retry behavior and confirm duplicate ticks cannot execute a completed job twice.

A running process and passing automated tests do not replace staging evidence for each supported action type.


## Failure handling

Approved job execution retries only transient provider/network failures. The API re-queues a job for at most three total attempts, with 30-second then 60-second delays. Authorization, revoked membership, validation and stale-approval failures are terminal. Each retry and final failure is recorded in the organisation audit trail. The worker process separately backs off when its authenticated API tick request fails.
