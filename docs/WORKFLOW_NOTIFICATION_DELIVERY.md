# OneCore workflow notification delivery

OneCore supports workflow assignment and overdue reminders through an encrypted email outbox and an opt-in SMS/WhatsApp delivery outbox. Workflow transactions enqueue messages; provider network calls run asynchronously in the dedicated background worker.

## Channels and consent

Each organization membership has independent channel preferences:

- Email defaults to enabled for existing workflow email behavior.
- SMS defaults to disabled.
- WhatsApp defaults to disabled.

Users can manage their own preferences from the workflow notification settings API:

- `GET /api/v1/workflows/notifications/preferences`
- `PUT /api/v1/workflows/notifications/preferences`

The update accepts boolean `email`, `sms`, and `whatsapp` fields. SMS and WhatsApp are queued only when the member has opted in, has a phone number in E.164 format (for example `+2547XXXXXXXX`), and the relevant provider integration is enabled and fully configured. No SMS or WhatsApp is sent merely because a phone number exists.

## Delivery architecture

- Workflow create, transition and escalation transactions enqueue encrypted, idempotent messages.
- Email uses `identity_email_deliveries`; the existing worker sends through SMTP with STARTTLS and bounded retries.
- SMS and WhatsApp use `workflow_notification_deliveries`. The outbox stores encrypted message payloads, a hash of a random per-delivery callback token, channel, recipient, tenant/branch, attempts, retry time, provider message ID, provider status and delivery timestamps.
- The background worker uses the dedicated `onecore_identity_email_worker` NOBYPASSRLS role. It can read and update only the email and workflow-channel outboxes; it does not need user, MFA or general tenant-table access.
- PostgreSQL RLS is forced on the new outbox. API inserts require a verified organization and active membership context. The worker uses a bounded worker-only policy plus the restrictive branch policy. Provider callbacks can access only the row bound to the unguessable callback token.
- Unique organization/user/channel/event keys prevent duplicate enqueueing when a workflow transaction or worker is retried.
- The worker claims a bounded batch with `FOR UPDATE SKIP LOCKED`, retries transient network/429/5xx failures with exponential backoff (maximum eight attempts, capped at one hour), and expires pending deliveries after seven days.
- A provider HTTP acceptance is recorded as `accepted`, not `delivered`. Final SMS/WhatsApp status callbacks update `provider_status`, `provider_message_id`, `provider_updated_at`, and `delivered_at`. Duplicate callbacks are idempotent.
- SMTP success means the SMTP server accepted the message; it is not a mailbox delivery receipt.

## Provider contracts

### SMS adapters

Set `INTEGRATION_SMS_ENABLED=true`, choose `SMS_PROVIDER=twilio` or `SMS_PROVIDER=generic_rest`, and configure `SMS_BASE_URL`, `SMS_API_KEY`, `SMS_SENDER_ID`, and `WORKFLOW_NOTIFICATION_CALLBACK_BASE_URL`.

**Twilio (built-in):**
- `SMS_BASE_URL`: the account's HTTPS Messages endpoint, such as `https://api.twilio.com/2010-04-01/Accounts/AC.../Messages.json`.
- `SMS_API_KEY`: `ACCOUNT_SID:AUTH_TOKEN`; OneCore uses HTTP Basic authentication.
- `SMS_SENDER_ID`: approved Twilio sender number or sender ID.

OneCore submits `To`, `From`, `Body`, and a per-delivery `StatusCallback` URL as form data. Twilio receipt callbacks are verified with `X-Twilio-Signature` using the auth token before the delivery row can be updated. The callback token is embedded in the callback path and stored only as a SHA-256 digest.

**Generic REST adapter:**
- `SMS_BASE_URL`: exact HTTPS provider send endpoint.
- `SMS_API_KEY`: bearer token.
- `SMS_SENDER_ID`: approved sender ID or number.

OneCore sends a JSON POST containing `to`, `from`, `text`, `client_reference`, and `status_callback_url`, plus `Authorization: Bearer <SMS_API_KEY>`. The compatible provider must call the supplied callback URL with a JSON body containing `status` and optionally `message_id`/`provider_message_id`. The per-delivery token is in the callback URL path and is never stored in plaintext in the database.

A provider with a different API format requires a provider-specific adapter rather than assuming compatibility.

### WhatsApp Cloud API

Set `INTEGRATION_WHATSAPP_ENABLED=true` and configure:

- `WHATSAPP_BASE_URL`: HTTPS Meta Graph API base, for example `https://graph.facebook.com/v22.0`.
- `WHATSAPP_TOKEN`: Meta access token.
- `WHATSAPP_PHONE_NUMBER_ID`: registered WhatsApp Business phone-number ID.
- `WHATSAPP_WEBHOOK_VERIFY_TOKEN`: random verification token for Meta's webhook subscription handshake.
- `WHATSAPP_APP_SECRET`: Meta application secret used to verify `X-Hub-Signature-256`.
- `WORKFLOW_NOTIFICATION_CALLBACK_BASE_URL`: the same public HTTPS webhook URL used for Meta subscription.

OneCore sends a text message to the Graph API and places the random callback token in `biz_opaque_callback_data`. Meta echoes it in the status webhook. The webhook GET handshake checks the verification token; POST callbacks require a valid Meta HMAC signature over the raw request body before any delivery row is accessed.

## Shared worker configuration

The API and worker must use the same `IDENTITY_EMAIL_ENCRYPTION_KEY`. The worker uses:

- `IDENTITY_EMAIL_WORKER_DATABASE_URL`: dedicated login that is a member of `onecore_identity_email_worker`.
- `ONECORE_DATABASE_RUNTIME_ROLE=onecore_identity_email_worker`.
- `ONECORE_PROCESS_ROLE=identity_email_worker`.
- `DATABASE_URL` for the existing restricted scheduler connection and `ALEMBIC_DATABASE_URL` only to satisfy settings validation; the worker never runs migrations.
- SMTP, SMS, WhatsApp and callback settings listed above.

Run `apps/api/scripts/provision_runtime_roles.sql` using the migration-owner connection before migrations, set a unique password on the worker login, and verify it is a member of `onecore_identity_email_worker`. Never use the migration owner or a superuser for the worker.

## Operations and release gates

The root Render Blueprint defines the background worker, but Render previously rejected the paid worker plan because billing information was missing. No worker service or provider charge is approved or provisioned yet. Do not sync the Blueprint until the owner reviews the plan and supplies billing details.

Before enabling either provider in production:

1. Set the API and worker environment values, with the same encryption key and callback base URL.
2. Confirm the SMS provider supports the documented REST contract or install its dedicated adapter.
3. Configure the Meta webhook URL, verification token and app secret, and confirm Meta signature verification.
4. Opt in a controlled test membership and verify the user has a valid E.164 phone number.
5. Send a test assignment and escalation, inspect outbox attempts/provider IDs, and confirm delivered/read/failed receipts update the correct tenant and branch row.
6. Test transient provider errors, rate limits, duplicate callbacks, expired tokens, and worker restart recovery.
7. Keep delivery payloads free of sensitive clinical, financial or personal request details; the message only directs the user to the authenticated OneCore workspace.

Until the worker is provisioned and real provider credentials are supplied, CI adapter tests prove request formatting and retry logic only. They do not prove a live SMS or WhatsApp provider delivered a message.


## Dead-letter operations

Transient failures are retried with bounded exponential backoff. After the eighth transient attempt, the delivery moves to the explicit `dead_letter` state and records `dead_letter_at`; permanent provider/configuration errors remain `failed`. Expired deliveries are cancelled and are not automatically replayed.

Organization managers with the workflow `manage` permission can inspect sanitized dead-letter metadata at:

- `GET /api/v1/workflows/notifications/dead-letter`
- `POST /api/v1/workflows/notifications/dead-letter/{delivery_id}/retry`

Both endpoints enforce the active organization and verified branch scope. Listing never returns encrypted payloads, recipient phone numbers, callback tokens or provider credentials. Manual replay is a single locked state transition from `dead_letter` to `pending`, resets the attempt counter and is audit logged. A repeated replay request cannot enqueue the same row again because the row is no longer in the dead-letter state.

The additive migration `0147_workflow_notification_dead_letter` introduces the timestamp, state constraint and scoped index. Apply it only in disposable staging first; production migration remains a separate release approval.
