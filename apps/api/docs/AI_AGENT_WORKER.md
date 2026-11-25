# OneCore AI approved-job processing

OneCore AI approved-job execution runs inside the existing FastAPI application
lifespan on the existing Render service:

- Service: `onecore-digital-hub`
- Origin: `https://onecore-digital-hub.onrender.com`
- Internal tick: `POST /api/v1/ai-platform/internal/agent-worker/tick`

Do not deploy `onecore-ai-agent-worker` or any other separate AI Render service.
The API process owns database sessions, durable queue claims, tenant/branch
authorization, provider credentials, allow-listed action execution and audit
records. The internal poller calls the authenticated tick route on the same
canonical API origin; it does not use a separate process or direct database
connection.

## API service environment

Configure these values only on the existing API service:

- `ONECORE_AI_WORKER_MODE=embedded`
- `ONECORE_AI_WORKER_API_URL=https://onecore-digital-hub.onrender.com`
- `ONECORE_AI_WORKER_TOKEN` — high-entropy secret, never exposed to browsers
- `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` until staging acceptance and
  explicit production release approval
- `INTEGRATION_AI_ENABLED`, `AI_BASE_URL`, `AI_API_KEY` and `AI_MODEL` —
  provider settings and credentials remain on the API only

The application ignores stale external-worker mode values and continues to use
the embedded topology. The worker token and execution feature flag are separate:
AI chat/provider access does not imply permission to execute agent actions.

## Approval and execution safety

An agent run starts as a proposal and requires approval by a different
organisation administrator. The API revalidates the approving actor, active
organisation membership, organisation status, AI entitlement, module permission,
agent scope and approved run state before execution. Only registered allow-listed
actions are supported; financial, payroll, clinical, credit, destructive and
access-control mutations remain excluded.

The queue uses PostgreSQL `FOR UPDATE SKIP LOCKED` so concurrent API instances
cannot claim the same active job. Jobs move through queued/running/completed or
failed states, use bounded retries and recover stale execution leases. Database
actions and job completion are committed in the same transaction, with
read-after-write verification and tenant-scoped audit records.

## Acceptance checks

1. Verify the FastAPI lifespan starts the embedded AI poller in the API service.
2. Verify the poller uses the canonical HTTPS API origin and internal token.
3. Verify invalid tokens are rejected and disabled execution returns no work.
4. Create a proposal and prove the maker cannot approve their own proposal.
5. Approve using a different authorised organisation administrator; verify only
   that approved job is eligible for execution.
6. Verify duplicate ticks/concurrent API instances cannot execute the same job
   twice; verify expired leases recover and retries are bounded.
7. Revoke membership, entitlement or permission before execution and prove the
   action fails closed without writes.
8. Verify read-after-write results and audit records are persisted.
9. Test API restart, provider/network failure, retry and terminal failure.
10. Confirm the AI runtime has no separate Render service or independent DB URL.

A healthy API or passing unit tests alone is not proof of production AI execution.
Keep the production execution flag disabled until isolated staging evidence and
an explicit release decision are recorded.
