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
- `DATABASE_URL` — the same restricted application login used by the API and granted membership in `onecore_api`
- `IDENTITY_EMAIL_WORKER_DATABASE_URL` — a dedicated login granted membership in `onecore_identity_email_worker`
- `ONECORE_DATABASE_RUNTIME_ROLE=onecore_identity_email_worker`
- `SECRET_KEY`
- `MFA_ENCRYPTION_KEY`
- `IDENTITY_EMAIL_ENCRYPTION_KEY`
- `PUBLIC_SITE_URL`
- `INTEGRATION_EMAIL_ENABLED=true`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USERNAME`, `EMAIL_PASSWORD`, `EMAIL_FROM`, `EMAIL_USE_STARTTLS=true`

The worker is not deployed by this code change. Render currently has only the API web service in this workspace. A background worker is a separate paid Render service; do not provision it or change the API's live configuration until its plan/cost and the production SMTP settings are approved. Render's service-type guidance recommends a background worker for continuously polling a durable queue: https://render.com/docs/service-types
