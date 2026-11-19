# Support operations and verification

## Public request lifecycle

The public `/support` route submits guest tickets through the existing FastAPI service. A guest ticket remains pending verification until the requester proves ownership of the submitted email address. Verification links carry a single-use token in the URL fragment; the browser removes the fragment before making the verification request. The API stores token hashes, enforces expiry and attempt limits, and issues a separate private access key after successful verification.

Public tracking and replies require both the ticket reference and the private access key. Ticket IDs or references alone do not authorize access. Internal notes and staff-only event history are excluded from public ticket responses. Public attachments are uploaded to private object storage, scanned, and downloaded only through a short-lived authorized URL.

## Email and SLA scheduling

The existing `onecore-identity-email-worker` Render worker also schedules support email outbox delivery and SLA alert scans. No separate support API or worker service is introduced. Support maintenance runs in the existing worker process on a short polling interval, alongside the existing identity email and workflow notification consumers.

The support outbox stores encrypted payloads and retries provider failures with bounded backoff. A successful provider acceptance is recorded with the provider message ID; it is not represented as final mailbox delivery. SLA scans persist warning/breach events and in-app notifications and automatically escalate eligible overdue tickets.

Migration `0116_support_worker_permissions` grants the existing `onecore_identity_email_worker` PostgreSQL role narrowly scoped support permissions:
- Read only the user identity/role fields needed to identify an active platform support actor.
- Read operational support ticket fields and update only status, activity timestamp and SLA markers.
- Read verification rows but update only delivery timestamps/error fields.
- Read the encrypted email outbox and update delivery/retry fields.
- Insert support ticket events and notifications for the ticket requester, assignee or active platform support staff.

The worker continues to assume its configured non-superuser, NOBYPASSRLS runtime role. It must not use the migration-owner credential or a superuser connection.

## Render configuration

The existing Render worker configuration already declares the following non-secret settings or secret references. Populate secret values in the existing Render service environment settings, not in chat or repository files:

- `IDENTITY_EMAIL_WORKER_DATABASE_URL`: dedicated worker login URL; the login must be a member of `onecore_identity_email_worker`.
- `ONECORE_DATABASE_RUNTIME_ROLE=onecore_identity_email_worker`: existing restricted runtime role.
- `IDENTITY_EMAIL_ENCRYPTION_KEY`: valid Fernet key used to encrypt support outbox payloads and identity delivery data.
- `RESEND_API_KEY`: provider API key used for email acceptance.
- `EMAIL_FROM`: verified sender identity accepted by the email provider.
- `PUBLIC_SITE_URL`: public OneCore origin used to construct verification links.
- `INTEGRATION_EMAIL_ENABLED=true`: enables provider delivery after credentials are configured.

For attachments, the existing API service also needs private object-storage credentials and the configured malware-scanning service. The API rejects attachment workflows if private storage or scanning is unavailable.

## Acceptance evidence required

Before declaring public support production-verified, run the public ticket submit, email verification, access-key tracking, public reply, staff reply, attachment authorization, feedback and reopening flows against staging. Verify token expiry/reuse, rate limits, tenant/branch isolation, private notes, notification read state, outbox retry and SLA escalation. Confirm the email provider accepts a real test message and that the worker can access support tables under its dedicated runtime role.

A missing provider key or staging credential does not justify leaving code paths unimplemented. It does mean real provider delivery and staging execution must remain marked implemented-but-not-verified until the environment is configured.


## Support administrator access

The `support_admin` platform role has `support.read` and `support.manage` API permissions. Migration `0116_support_worker_permissions` adds corresponding narrowly scoped RLS policies for ticket inbox/detail reads and updates, staff replies/internal notes, event history, verification resend, attachment handling, email outbox retry and support notifications. The normal API permission checks and `onecore_api` branch-scope restrictive policies still apply. The support worker role is separately granted only the operational columns needed for outbox delivery and SLA processing.
