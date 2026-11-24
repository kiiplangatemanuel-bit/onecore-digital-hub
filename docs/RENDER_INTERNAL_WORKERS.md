# Render API and internal workers

## Canonical public endpoint

The only public OneCore API service is:

`https://onecore-digital-hub.onrender.com`

The API owns authentication, tenant and branch authorization, approvals, audit records, provider credentials, and all production database access. AI and email background workers are execution processes in the same Render workspace/project and repository; they are not additional public APIs and must not have customer-facing Render domains.

## Service roles

| Service | Render type | Public URL | Data access |
|---|---|---|---|
| `onecore-digital-hub` | Web service | `https://onecore-digital-hub.onrender.com` | Existing production database through the API runtime role |
| `onecore-identity-email-worker` | Background worker | None | Dedicated restricted email-worker login and outbox permissions only |
| `onecore-ai-agent-worker` | Background worker | None | No database credentials; authenticated HTTPS calls to the API |

The AI worker must receive only:
- `ONECORE_AI_WORKER_TOKEN`, linked from the API service
- `ONECORE_AI_WORKER_API_URL=https://onecore-digital-hub.onrender.com`
- Optional non-secret process settings such as `LOG_LEVEL`

Do not put `DATABASE_URL`, `ALEMBIC_DATABASE_URL`, Supabase credentials, AI-provider keys, user-token signing secrets, or migration credentials on the AI worker. The API remains the only component that accesses AI-provider credentials or the database for AI jobs.

The email worker is different from the AI worker: it needs a dedicated, non-superuser, `NOBYPASSRLS` database login with narrowly scoped outbox permissions. Its `DATABASE_URL` and `IDENTITY_EMAIL_WORKER_DATABASE_URL` must use that dedicated worker login. The login must be a member of `onecore_identity_email_worker`, which is the role selected by `ONECORE_DATABASE_RUNTIME_ROLE`. Do not supply a migration-owner `ALEMBIC_DATABASE_URL` to this worker; the settings fallback validates the same restricted `DATABASE_URL`, and the worker never runs migrations.

## Safe migration of the existing Render resource

The live email resource was observed as a public web service even though `render.yaml` defines it as a background worker. Do not simply delete or recreate the live resource without a controlled cutover.

1. Confirm the API service and current deploy are healthy; keep the existing API URL unchanged.
2. Create an isolated staging database and stage the email-worker login/role membership and outbox grants there.
3. Verify the email worker can assume `onecore_identity_email_worker` and can read/update only the intended outbox tables. A `permission denied to set role` error means the configured login lacks the required role membership; investigate and correct this in staging first.
4. Run email delivery, retry, expiry, provider failure, and graceful SIGTERM tests in staging. Verify provider receipts and that no email payloads or credentials appear in logs.
5. Provision the AI worker as a private background worker in the same Render project. Verify its environment contains only the API URL, linked worker token, and non-secret process settings. Keep `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` until explicit staging acceptance.
6. Schedule a controlled cutover from the legacy public email web service to the private worker. Do not expose a worker health endpoint or assign it a public domain. Confirm the queue is drained/claimed safely and monitor delivery after cutover.
7. Reconcile the live API's auto-deploy setting with `autoDeployTrigger: checksPass` in `render.yaml`; production deploys must wait for checks rather than deploying every commit.
8. Verify the public API at its existing URL, the private worker process logs, email delivery receipts, and AI execution remaining disabled.

## Production safety boundaries

- Do not reset, truncate, or replace the production database.
- Do not change, recreate, or bootstrap over the existing Root Superadmin identity.
- Do not apply migrations or role grants to production as part of worker provisioning until staging verification and a reviewed release plan are complete.
- A successful Render deploy is not acceptance: verify the process, database role, tenant isolation, provider receipts, and failure recovery.
