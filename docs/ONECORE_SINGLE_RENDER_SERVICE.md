# OneCore AI and email runtime

## Single Render service

OneCore has one public Render application service:

`onecore-digital-hub` — `https://onecore-digital-hub.onrender.com`

AI and email are capabilities hosted inside this API application. Do not provision separate Render web services, background workers, or public domains for either capability.

The FastAPI lifespan starts the email delivery loop and the API-internal approved AI job processing loop. No independent AI or email process is launched. The AI poller calls the internal worker endpoint on the same canonical API origin; the API remains responsible for authentication, authorization, tenant/branch scope, approved-job claims, action execution, audit records, and database access.

## Database and secrets

- The API's normal database connection uses the existing restricted `onecore_api` runtime role.
- Identity email delivery uses `IDENTITY_EMAIL_WORKER_DATABASE_URL` configured on the same API Render service. This must be a dedicated non-superuser, NOBYPASSRLS login allowed to assume `onecore_identity_email_worker`; keep its grants limited to the email delivery/outbox tables.
- Keep the email provider key and encryption key on the API service only.
- The API's internal AI tick uses a server-only authentication token and the same API origin. It must not have a separate database URL, Supabase credentials, or direct database access.
- Keep `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` until staging verification and explicit release approval. AI chat/provider integration and AI job execution are separate controls; do not enable job execution just to make AI chat available.

## Render configuration

`render.yaml` defines the API web service and unrelated scheduled tasks only. It must not define `onecore-identity-email-worker` or `onecore-ai-agent-worker`.

Required API service settings:
- `ONECORE_AI_WORKER_API_URL=https://onecore-digital-hub.onrender.com`
- `ONECORE_AI_WORKER_TOKEN` generated as a secret on the API service
- `IDENTITY_EMAIL_WORKER_DATABASE_URL` configured as a secret on the same API service
- `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` until accepted

## Safe rollout

1. Review and test the source change; do not deploy directly to production before staging.
2. Confirm the dedicated email DB login can assume `onecore_identity_email_worker` in staging and cannot access unrelated tenant or business tables.
3. Verify the API lifespan starts email processing and AI polling only under the configured flags; verify cancellation and graceful restart.
4. Test email provider acceptance, delivery receipts, idempotency, retry/backoff, expiry, and outbox recovery.
5. Test AI job authentication, approved-only claims, tenant/branch isolation, audit trail, timeout, retry, and disabled execution.
6. Remove the legacy public email web service only after staging passes and a controlled cutover is approved. No separate AI worker service should be created.
7. Keep the canonical API URL unchanged. Verify `/ready`, organization sign-in, admin sign-in, email delivery, and AI endpoints after deployment.

## Production safety

Do not reset or replace the production database, run unverified migrations, alter Root Superadmin credentials/identity, or grant broad database permissions as part of this change. Live Render service deletion/configuration changes require a reviewed cutover after staging acceptance.
