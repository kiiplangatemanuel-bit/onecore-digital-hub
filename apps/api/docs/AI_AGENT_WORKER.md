# OneCore AI approved-job processing

Approved OneCore AI jobs are processed inside the existing FastAPI application lifespan on the single Render service `onecore-digital-hub` (`https://onecore-digital-hub.onrender.com`). There is no standalone AI worker executable, process, Render service, Docker Compose service or independent worker deployment manifest.

The API owns queue claims, database sessions, tenant and branch authorization, approval checks, allow-listed action execution, retries, stale-lease recovery and audit records. The API's internal tick is authenticated with `ONECORE_AI_WORKER_TOKEN`; that secret is stored only on the API service and is never exposed to browsers. AI provider credentials remain on the API service. No separate AI worker database URL or provider credentials exist.

## Approval and execution safety

An agent run starts as a proposal and requires approval by a different authorised organisation administrator. Before execution, the API revalidates the approving actor, active organisation membership, organisation status, AI entitlement, module permission, agent scope and approved run state. Only registered allow-listed actions are supported; financial, payroll, clinical, credit, destructive and access-control mutations remain excluded.

The durable queue uses PostgreSQL `FOR UPDATE SKIP LOCKED` so concurrent API instances cannot claim the same active job. Jobs move through queued/running/completed or failed states, use bounded retries and recover stale execution leases. Database actions and job completion are committed in the same transaction, with read-after-write verification and tenant-scoped audit records.

## Acceptance checks

1. Verify the FastAPI lifespan starts AI processing in the existing API service.
2. Verify the internal tick is authenticated and disabled execution returns no work until the release gate is approved.
3. Create a proposal and prove the maker cannot approve their own proposal.
4. Approve using a different authorised organisation administrator; verify only that approved job is eligible for execution.
5. Verify concurrent API instances cannot execute the same job twice; verify expired leases recover and retries are bounded.
6. Revoke membership, entitlement or permission before execution and prove the action fails closed without writes.
7. Verify read-after-write results and audit records are persisted.
8. Test API restart, provider/network failure, retry and terminal failure.
9. Confirm no independent AI process, service, Docker Compose entry or deployment manifest remains.

A healthy API or passing unit tests alone is not proof of production AI execution. Keep the production execution feature flag disabled until isolated staging evidence and an explicit release decision are recorded.
