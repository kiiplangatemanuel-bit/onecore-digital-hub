# OneCore AI deployment contract

OneCore AI is a shared integration capability of the existing OneCore Digital Hub FastAPI modular monolith, embedded in eligible modules and OneCore Technologies Ltd operations. It is not a product, subscription item or assignable module.

## Runtime topology

- API: the existing Render web service `onecore-digital-hub`. It owns identity, organization membership, branch scope, permissions, subscription entitlements, provider credentials, approval state, database transactions and audit records.
- Target worker: `onecore-ai-agent-worker`, an internal Render background worker in the same Render project. It polls the API's authenticated HTTPS `POST /api/v1/ai-platform/internal/agent-worker/tick` endpoint using `x-onecore-ai-worker-token`. The worker rejects non-HTTPS API URLs and has no database or provider credentials. **Current deployment note:** the existing Render project does not yet contain this worker service; the API therefore defaults to the embedded HTTP poller (`ONECORE_AI_WORKER_MODE=embedded`) until a dedicated worker is provisioned. Do not switch the API to `external` before the worker is live.
- Database: only the API receives its production database connection. The AI worker must not receive `DATABASE_URL`, `ALEMBIC_DATABASE_URL`, database usernames/passwords, or Supabase credentials.
- Provider: only the API receives AI provider credentials. The worker does not call the model provider directly; it asks the API to process an approved job.

## API environment

Configure on the existing `onecore-digital-hub` Render service:

| Variable | Purpose |
| --- | --- |
| `ONECORE_AI_WORKER_TOKEN` | Generated high-entropy service token; never commit or expose it to browsers |
| `ONECORE_AI_WORKER_MODE` | `embedded` until the dedicated worker is deployed; then switch to `external` |
| `ONECORE_AI_AGENT_EXECUTION_ENABLED` | Keep `false` until all release gates pass |
| `ONECORE_AI_AGENT_EXECUTION_ENABLED` | Keep `false` until all release gates pass |
| `INTEGRATION_AI_ENABLED` | Enable the primary provider only after credentials are configured |
| `AI_BASE_URL` | OpenAI-compatible API base URL |
| `AI_API_KEY` or `OPENAI_API_KEY` | Server-side provider secret |
| `AI_MODEL` | Provider model identifier |

Optional fallback and tertiary providers use `INTEGRATION_AI_FALLBACK_ENABLED`, `AI_FALLBACK_BASE_URL`, `AI_FALLBACK_API_KEY`, `AI_FALLBACK_MODEL`, and corresponding `AI_TERTIARY_*` variables. Keep provider secrets only in Render secret environment variables.

## Worker environment

The worker receives only:

- `ONECORE_AI_WORKER_TOKEN`, linked from the API service's generated token.
- `ONECORE_AI_WORKER_API_URL`, the authenticated HTTPS URL of the existing API.
- Non-secret process/runtime settings required to start the container.

Do not add database credentials, provider API keys, user JWT signing secrets, or migration credentials to this worker. The worker has no public HTTP listener and is not a separate API.

## Execution safety

The API returns no work while `ONECORE_AI_AGENT_EXECUTION_ENABLED=false`. When enabled after acceptance, the API claims queued jobs and rechecks the approving user's active organization membership, organization status, existing module entitlement, organisation AI feature control, module permission and approved run state before executing allow-listed operations. Unsupported financial, payroll, clinical, credit, destructive and access-control operations remain out of scope.

Approval and execution are distinct states. A job must be approved before it can enter the execution queue. Execution results and failures are persisted and audited by the API.

## Release gates before enabling production execution

1. CI runners execute real backend and frontend jobs and all required checks pass.
2. Alembic has one head; migrations are tested against an isolated database representing the production revision. Do not manually edit production migration state.
3. Tenant and branch isolation, including queue RLS and cross-tenant negative tests, passes.
4. Authorization, maker-checker separation, audit records, idempotency, retries and failure recovery pass.
5. A staging worker completes an approved job through the API and reports a verified result; an unapproved job is never executed.
6. The worker environment is inspected to confirm there are no database or provider credentials.
7. Production rollout is explicitly approved after staging evidence is reviewed.

The Render Blueprint deliberately sets `ONECORE_AI_AGENT_EXECUTION_ENABLED=false`. Do not change it to true merely to make the worker appear active; a healthy worker may poll while execution remains safely disabled.
