# OneCore AI execution worker

OneCore AI agent actions execute only after an administrator approves an agent run. The worker rechecks the actor, active organization membership, organization status, AI entitlement, current permissions and each action's read-after-write result. The database queue uses row locking with `SKIP LOCKED`, so multiple worker replicas do not claim the same queued job.

## Recommended Render deployment

Deploy a separate **Background Worker** from the same repository and release commit as the API.

- Root directory: `apps/api`
- Build command: `pip install -r requirements.txt`
- Start command: `python -m app.workers.ai_agent_worker`
- Required environment: the same database connection and application settings required by the API, plus `ONECORE_AI_WORKER_TOKEN`.
- Optional environment: `ONECORE_AI_WORKER_IDLE_SECONDS=2`, `ONECORE_AI_WORKER_ERROR_SECONDS=5`, `LOG_LEVEL=INFO`.
- Set `ONECORE_AI_WORKER_MODE=external` on the API service so it does not also run the embedded queue consumer. The internal authenticated tick endpoint remains available for controlled diagnostics/operations.

Use a high-entropy worker token, store it only in the Render secret environment, and never expose it to browser clients. The dedicated process refuses to start without the token, handles SIGTERM/SIGINT, logs completed job IDs/action counts, and retries transient failures. Scale replicas only after observing queue latency and database capacity; PostgreSQL row locks protect claims.

## Internal tick endpoint

`POST /api/v1/ai-platform/internal/agent-worker/tick` requires `X-OneCore-AI-Worker-Token`. Invalid/missing tokens return 404. The endpoint is intended for protected operational checks, not browser use. Do not publish the token or configure a public scheduler that stores it in a client.

## Acceptance checks

1. Configure the worker and API to use the same staging database and release SHA.
2. Verify the worker process is healthy and remains running after a graceful restart.
3. Create an agent run with an action, approve it as an organization administrator, and observe the durable job move queued → running → completed.
4. Confirm the resulting record exists in the same organization and that the execution result contains `verified: true`.
5. Repeat with revoked membership, disabled organization, missing entitlement and insufficient permission; each must fail closed without performing the action.
6. Confirm two worker replicas do not execute the same job and that a transient worker restart does not duplicate a completed action.

A running process and passing automated tests do not replace staging evidence for each supported action type.
