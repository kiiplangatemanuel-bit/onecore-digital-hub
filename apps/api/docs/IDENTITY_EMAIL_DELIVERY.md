# Identity email delivery

## Delivery model

Account verification and password-reset requests create a durable outbox row in the
same database transaction as the corresponding one-time token and audit event. The
outbox stores account/purpose metadata and an encrypted payload; recipient address,
subject, body and one-time URL are encrypted with Fernet. Plaintext tokens are not
stored in the outbox or token tables.

The FastAPI lifespan in the existing Render service
`onecore-digital-hub` starts `_identity_email_delivery_loop`. The dispatcher is
part of the API application lifecycle and uses the API service's environment. Do
not deploy a separate email Render service for the target architecture.

The API's ordinary database role may enqueue/cancel its own account-owned rows.
The dispatcher uses the dedicated `onecore_identity_email_worker` NOBYPASSRLS
login through `IDENTITY_EMAIL_WORKER_DATABASE_URL`, configured as a secret on
the same API Render service. This is a narrowly scoped database credential for
the email dispatcher, not a separate Render process. Do not grant it access to
unrelated tenant/business tables.

## Provider and API environment

The implementation sends through the Resend HTTPS API. Configure these values
only in the existing `onecore-digital-hub` Render service environment:

- `INTEGRATION_EMAIL_ENABLED=true`
- `RESEND_API_KEY`
- `RESEND_WEBHOOK_SECRET` (for signed provider delivery events)
- `EMAIL_FROM` (verified sender)
- `IDENTITY_EMAIL_ENCRYPTION_KEY` (dedicated Fernet key)
- `IDENTITY_EMAIL_WORKER_DATABASE_URL` (dedicated NOBYPASSRLS outbox login)
- `PUBLIC_SITE_URL` (canonical public HTTPS site)

The dispatcher uses the stable provider idempotency key
`onecore-identity-email-{delivery_id}`. It does not log provider response bodies
or recipient payloads. Configure SPF, DKIM and DMARC for the sender domain and
configure the Resend webhook destination on the same API origin.

Generate a dedicated Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Never commit this key, reuse MFA/healthcare keys, print it in logs or rotate it
without a planned re-encryption/drain procedure. Losing the key makes queued
messages undecryptable.

## Concurrency, retries and recovery

The dispatcher claims due rows with PostgreSQL `FOR UPDATE SKIP LOCKED`, marks
them `sending`, and holds a row lock while the provider request is in progress.
Concurrent API instances therefore cannot send the same active claim. A stable
Resend idempotency key protects retries if the provider accepted a message but the
process died before recording success.

The dispatcher enforces an eight-attempt ceiling, bounded exponential retry
delay, a ten-minute stale-send recovery window and an expiry check before send.
Expired messages are cancelled. Provider/network failures return eligible rows
to `pending` with a retry time; exhausted messages become `failed` for operator
review.

Provider HTTP acceptance is not proof of mailbox delivery. The payroll Resend
webhook currently verifies Svix signatures and records delivered, bounced,
complained, delayed or failed outcomes for payslip email rows. Do not claim
account-verification/password-reset inbox delivery receipts until a generic
identity-email webhook consumer is implemented and verified.

## Database role provisioning

Provision the roles before applying migration `0065_identity_email_outbox`:

```bash
psql "$ALEMBIC_DATABASE_URL" -v ON_ERROR_STOP=1 -f scripts/provision_runtime_roles.sql
```

Set a unique strong password for `onecore_identity_email_worker` using the
database provider's administrative tooling, then configure its connection URL
only on the existing API service. The migration grants the API limited enqueue
and cancellation privileges and grants the dedicated email role its narrow
outbox queue privileges. Never grant general UPDATE or DELETE on the outbox or
SACCO financial tables.

## Verification

CI tests cover encrypted payload round-tripping, plaintext exclusion, invalid
key fail-closed behavior, provider send success, retry scheduling, expiry
cancellation and database role/RLS behavior. Payroll acceptance tests cover
signed Resend webhook outcomes and provider message-ID matching.

Staging/production acceptance must additionally verify the real Resend sender,
API service environment, same-origin webhook route, provider acceptance, delivered
and bounced/complained events, duplicate webhook replay, retry after transient
failure, stale-send recovery and API restart. No live provider deliverability is
claimed until those checks have run against the configured provider.
