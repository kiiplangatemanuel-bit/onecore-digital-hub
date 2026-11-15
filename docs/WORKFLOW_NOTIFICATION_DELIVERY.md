# OneCore workflow email notifications

The workflow engine now queues an encrypted email when an approval is assigned and sends an overdue reminder to the assigned approvers and eligible organization administrators. The notification includes the request title, step name, due time and a link to `/app/workflows`; it does not include sensitive request payloads.

## Delivery architecture

- FastAPI workflow create/step-transition transactions write encrypted, idempotent messages to the existing `identity_email_deliveries` outbox.
- A single background worker runs the overdue scan every 60 seconds and drains the encrypted email outbox every 10 seconds.
- The scheduler uses the `onecore_api` NOBYPASSRLS role and verified organization context.
- The delivery loop uses the separate `onecore_identity_email_worker` NOBYPASSRLS role. It can read pending outbox items and update delivery status only.
- Unique `(user_id, event_key)` constraints prevent duplicate messages when a scan is repeated.
- SMTP failures are retried with bounded exponential backoff; messages stop after the configured maximum attempts or expiry.

## Render worker configuration required

The worker command is:

```bash
python -m app.workers.identity_email_delivery
```

Use the same repository and Docker context as the API (`apps/api/Dockerfile`, context `apps/api`). Configure these environment-variable names on the worker, using the existing production values without committing or copying secrets into source control:

- `APP_ENV=production`
- `DATABASE_URL` — the same restricted application login used by the API; the scheduler assumes `onecore_api` transaction-locally
- `ALEMBIC_DATABASE_URL` — valid Supabase PostgreSQL URL required by production settings validation; the worker does not run migrations
- `IDENTITY_EMAIL_WORKER_DATABASE_URL` — a dedicated login granted membership in `onecore_identity_email_worker`
- `ONECORE_DATABASE_RUNTIME_ROLE=onecore_identity_email_worker`
- `SECRET_KEY`
- `MFA_ENCRYPTION_KEY`
- `CORS_ORIGINS` — explicit HTTPS origins
- `PORTAL_REDIRECT_ORIGINS` — explicit HTTPS origins
- `TRUSTED_HOSTS` — explicit hostnames; no wildcard
- `FORCE_HTTPS=true`
- `IDENTITY_EMAIL_ENCRYPTION_KEY`
- `PUBLIC_SITE_URL`
- `INTEGRATION_EMAIL_ENABLED=true`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USERNAME`, `EMAIL_PASSWORD`, `EMAIL_FROM`, `EMAIL_USE_STARTTLS=true`

The worker is a separate Render background service defined in the root `render.yaml` Blueprint. It runs `python -m app.workers.identity_email_delivery`, polls the encrypted outbox, and runs the overdue-workflow email scan. The worker uses a bounded batch size of 10, handles SIGTERM/SIGINT by draining its current batch, and is configured with a 300-second Render shutdown window. It does not receive the API's MFA encryption key: set `ONECORE_PROCESS_ROLE=identity_email_worker`; production settings validation skips the MFA key only for this email-only process. It still receives a generated, worker-only `SECRET_KEY` because the shared settings model validates it.

The Blueprint `onecore-production-blueprint` was created with auto-sync disabled. Its first plan is blocked because the Render workspace needs payment information (`need_payment_info`) for the paid `starter` worker plan. No worker service has been created and no recurring worker charge has been approved. Add billing details, review the Blueprint plan, then explicitly approve the first sync. The existing API service is intended to be adopted by name rather than duplicated. Before enabling it, run `apps/api/scripts/provision_runtime_roles.sql` using the migration-owner connection and verify the worker login is a member of `onecore_identity_email_worker`. The API must have the same `IDENTITY_EMAIL_ENCRYPTION_KEY` and email configuration for queueing. On the worker, set `ALEMBIC_DATABASE_URL` to the same restricted application URL as `DATABASE_URL` solely to satisfy settings validation; the worker never runs Alembic. Keep the migration-owner credential exclusively on the API deployment/migration path. The worker requires `DATABASE_URL` for the scheduler's transaction-local `onecore_api` role and `IDENTITY_EMAIL_WORKER_DATABASE_URL` for the outbox delivery role. Render's service-type guidance recommends a background worker for continuously polling a durable queue: https://render.com/docs/service-types


## Production permissions and security verification

The production Supabase project has been hardened so `anon` and `authenticated` have no direct table or sequence privileges in `public`, and cannot execute public functions. Identity/MFA tables now have forced RLS with a backend-only policy. The API's outbox permissions are limited to SELECT/INSERT and column-level cancellation updates; the worker has SELECT/UPDATE on the outbox only and cannot read users or MFA tables. The equivalent Alembic migration is idempotent so it can record the production hotfix during the next controlled deployment.
