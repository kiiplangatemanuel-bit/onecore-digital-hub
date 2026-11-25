# OneCore AI deployment contract

OneCore AI is a shared capability inside the existing OneCore Digital Hub FastAPI modular monolith. It is not a separate product, API, Render service or independently deployed worker.

## Single-service runtime

The only public Render application service for API, AI and email is:

- Service: `onecore-digital-hub`
- Origin: `https://onecore-digital-hub.onrender.com`

The FastAPI application lifespan starts the AI approved-job polling loop. The loop uses the API's internal authenticated tick endpoint on the same canonical origin. The API itself owns database sessions, queue claims, tenant and branch context, authorization, action execution, provider credentials and audit records. No separate AI worker process/service is deployed.

The same FastAPI lifespan starts identity email outbox delivery. Email dispatch uses the API service's environment and the narrowly scoped email-outbox database login configured on that same service. No separate email Render service is deployed.

## API service environment

Configure these values only on the existing `onecore-digital-hub` Render service:

| Variable | Purpose |
| --- | --- |
| `ONECORE_AI_WORKER_MODE=embedded` | Required single-service execution mode |
| `ONECORE_AI_WORKER_API_URL=https://onecore-digital-hub.onrender.com` | Same-origin internal AI tick URL |
| `ONECORE_AI_WORKER_TOKEN` | High-entropy internal token; never expose to browsers |
| `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` | Fail-closed until staging acceptance and release approval |
| `INTEGRATION_AI_ENABLED` | Enable AI provider integration only when configured |
| `AI_BASE_URL` | OpenAI-compatible provider endpoint |
| `AI_API_KEY` or `OPENAI_API_KEY` | Server-side provider credential |
| `AI_MODEL` | Provider model identifier |
| `INTEGRATION_EMAIL_ENABLED` | Enable email outbox delivery |
| `RESEND_API_KEY` | Server-side Resend API credential |
| `RESEND_WEBHOOK_SECRET` | Verify provider delivery events |
| `EMAIL_FROM` | Verified sender identity |
| `IDENTITY_EMAIL_ENCRYPTION_KEY` | Fernet key for encrypted outbox payloads |
| `IDENTITY_EMAIL_WORKER_DATABASE_URL` | Dedicated NOBYPASSRLS email-outbox login, used by the API-hosted dispatcher only |

Optional fallback and tertiary AI providers remain server-side API environment variables. Never put AI, email, database, encryption or worker secrets in frontend variables, source control or CI logs.

## Concurrency and duplicate prevention

- Email claims use PostgreSQL row locks with `FOR UPDATE SKIP LOCKED`; only one API instance can claim a given due row at a time.
- Email sends use a stable provider idempotency key derived from the immutable delivery ID. A retry of the same delivery reuses the same key.
- Stale `sending` rows are eligible for bounded recovery; expiry and maximum-attempt rules are checked before sending.
- AI jobs use PostgreSQL `FOR UPDATE SKIP LOCKED`, durable queued/running/completed/failed states, execution leases and bounded retries.
- AI action execution revalidates the approving administrator, active organisation membership, entitlement, module permission and approved run state before applying allow-listed actions.
- AI action writes and completion state are committed in the same database transaction. The supported action set remains deliberately limited; financial, payroll, clinical, credit and access-control mutations are not enabled by this worker.

## Verification and rollout

1. Run backend tests for email outbox encryption, provider idempotency, retries, expiry, delivery receipts and RLS.
2. Run AI tests for maker-checker approval, worker-token validation, approved-only execution, SKIP LOCKED concurrency, stale lease recovery, tenant/branch isolation and audit records.
3. Verify the FastAPI lifespan starts both loops in the existing API process and cancels them on shutdown.
4. Verify the API's Resend webhook signature and provider message-ID matching; provider acceptance is not the same as mailbox delivery.
5. In isolated staging, verify `/health`, `/ready`, AI routes and email webhook through the same API origin.
6. Keep `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` in production until all staging evidence passes and the release is explicitly approved.
7. Only after the API-hosted email dispatcher has passed staging and production smoke tests may the legacy standalone `onecore-identity-email-worker` Render service be decommissioned. Do not create a separate AI worker service.

A passing unit test or healthy API alone does not prove production provider deliverability. Verify the configured sender domain, Resend webhook destination, delivery event and failure/retry behavior before marking email operational.
