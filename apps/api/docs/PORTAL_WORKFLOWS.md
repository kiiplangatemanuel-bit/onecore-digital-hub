# OneCore real registration and support workflows

This release adds two database-backed workflows to the shared OneCore API.

## Organisation registration and activation policy

OneCore uses one public registration flow backed by the existing organisation, identity, catalogue, subscription, payment and audit services. Registration is not retired and does not create an immediately active tenant.

1. The public frontend submits the organisation, authorised representative, contact details, selected Starter/Custom/Enterprise package and solution categories to `POST /api/v1/auth/register-organization`.
2. The API validates the live catalogue, package entitlements, module dependencies, pricing, unique email and organisation slug. It creates the customer user, inactive organisation, owner membership, company-verification record, pending subscription, registration order and single-use email/payment token hashes in one transaction.
3. The customer receives email verification and a time-limited payment link. Raw verification and payment tokens are not persisted as plaintext or returned in API response bodies.
4. The payment page reads `GET /api/v1/organization-registration/{token}`; the customer can request an STK push through `POST /api/v1/organization-registration/{token}/stk-push`. Provider callbacks are authenticated by the opaque callback token and reconcile the payment against the pending order.
5. Payment success alone does not activate the organisation. Email verification consumes its one-time token, and a separately authorised company-verification reviewer must approve the submitted registration evidence.
6. The organisation and user become active only after payment is verified, email is verified and company review is approved. Rejected, expired or unpaid registrations remain inactive and are handled through the existing review/recovery workflow.
7. The first user receives only `org_admin` membership for that customer organisation and `platform_role=customer`. Public registration cannot create platform staff or Superadmin accounts.

This is the governing policy for public signup. Consultation and quotation remain available for Enterprise or assisted onboarding, but must not block the standard registration endpoint with a blanket 403. Package selection and prices come from the server-side catalogue; the browser cannot set prices or grant entitlements.

Required backend environment:
- `INTEGRATION_EMAIL_ENABLED=true`
- `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_FROM`
- `EMAIL_USERNAME` and `EMAIL_PASSWORD` when required by the SMTP provider
- `EMAIL_USE_STARTTLS=true` for providers requiring STARTTLS
- `PUBLIC_SITE_URL` set to the public frontend origin that serves `/verify-email`

If the mail provider is not configured, registration fails with HTTP 503 before committing user and organization records. Configure the SMTP provider and test delivery in staging before enabling the registration CTA in production.

## Support tickets

Guest support:
- `POST /api/v1/support/public/tickets` creates a ticket and first message.
- The API returns a ticket number and a high-entropy one-time-displayed guest access token. Only the SHA-256 token hash is stored.
- `GET /api/v1/support/public/tickets/{ticket_number}` and `POST /api/v1/support/public/tickets/{ticket_number}/messages` require the `X-Support-Access-Token` header.
- A guest cannot access another ticket by guessing its ticket number; the token is checked using constant-time comparison.

Authenticated support:
- `POST /api/v1/support/tickets`, `GET /api/v1/support/tickets`, `GET /api/v1/support/tickets/{ticket_number}` and `POST /api/v1/support/tickets/{ticket_number}/messages` use the normal OneCore bearer token.
- Organization ID is accepted only when the signed-in user has an active membership in that organization.
- Users can view tickets they created; organization administrators can view tickets belonging to their organization.
- Resolved and closed tickets cannot receive customer replies.

Platform support administration:
- `GET /api/v1/support/admin/tickets`, `GET /api/v1/support/admin/tickets/{ticket_number}`, `POST /api/v1/support/admin/tickets/{ticket_number}/messages`, `POST /api/v1/support/admin/tickets/{ticket_number}/notes` and `PATCH /api/v1/support/admin/tickets/{ticket_number}` require the corresponding `support.read` or `support.manage` platform permission. Internal notes are persisted with `is_internal=true` and are excluded from all requester-facing ticket responses; staff replies remain customer-visible.
- Assignment is limited to active platform administrators. Organization administrator status does not grant platform support privileges.
- Ticket creation, replies and administrative changes create audit events.

## Database and deployment

Apply the Alembic chain through revision `0049_verified_org_registration` before deploying the updated API. This includes:
- `0048_support_ticketing`: `support_tickets` and `support_messages`.
- `0049_verified_org_registration`: user phone and `email_verifications`.

All records use the configured OneCore SQLAlchemy database connection. In production, configure `SUPABASE_DB_URL` to the Supabase-managed PostgreSQL connection and run `alembic upgrade head` as a controlled release step. Do not expose database credentials or service-role keys to the browser.

The independent Support frontend requires `VITE_API_BASE_URL` to point to the shared API. Add the Support origin to the backend's explicit `CORS_ORIGINS`; the API allows the `X-Support-Access-Token` header for guest ticket access. The public registration frontend must use the same API origin.

The API process-local public-write limiter permits five organization registrations or guest ticket creations per IP per five minutes. This is a basic per-worker safety net; production ingress/WAF rate limits should also be enabled because in-memory limits are not shared across multiple API workers.

## Verified scope and known boundaries

These are implemented database-backed workflows, not static cards. Email delivery requires the SMTP environment above and a working provider. Live Supabase operation requires a configured Supabase project and applied migrations. The portal packages still use the shared API bearer-token model; cross-subdomain SSO, support attachments, email notifications on ticket replies, SLA automation and a granular support-agent role remain separate work.


### Public support ownership and SLA controls

Public tickets are created in `pending_verification`. The API stores only a SHA-256 hash of a high-entropy, single-use email-verification token with a 30-minute expiry. A successful verification exchanges that token for a separate ticket-scoped access key; ticket reference alone never grants conversation access. Verification links use a URL fragment so the token is not sent in HTTP referrer headers or ordinary access logs. Resend responses are generic and rate-limited.

Public requesters can track, reply, upload attachments and download only their ticket's scanned attachments using the separate access key. Staff-only notes are excluded from all requester responses. Support messages, assignments, status changes, feedback and reopening are audited. Requesters can submit 1–5 feedback after resolution and request reopening within `SUPPORT_REOPEN_WINDOW_DAYS`.

SLA targets use `SUPPORT_SLA_FIRST_RESPONSE_MINUTES` and `SUPPORT_SLA_RESOLUTION_MINUTES`, adjusted by priority (urgent 0.5x, high 0.75x, normal 1x, low 1.5x). When business-hour mode is enabled, the configured timezone, working-day window and comma-separated ISO holiday dates determine elapsed SLA minutes. Defaults are Monday–Friday, 08:00–17:00 Africa/Nairobi. These defaults are platform-wide; per-organisation calendars and per-policy overrides remain a future configuration layer.

Public verification and requester email notices use the existing Resend configuration. A provider response ID means accepted by the provider, not delivered to the recipient. If the provider is not configured, the ticket remains pending verification and the user can request a resend after the deployment is configured.


SLA alerts are evaluated by the existing API service's embedded scheduler (one-minute interval with a PostgreSQL advisory lock). First-response and resolution warning/breach timestamps prevent duplicate alerts. Alerts create persistent support notifications for the assigned agent and platform support administrators, plus immutable ticket event history. The scheduler uses the configured business-hour calendar and priority-adjusted due dates computed when the ticket is created or reprioritized. The current implementation does not pause a resolution clock while a ticket waits for customer input; that requires an explicit per-policy pause/resume accounting rule.


Support requester emails are stored in `support_email_outbox` as Fernet-encrypted payloads using the existing `IDENTITY_EMAIL_ENCRYPTION_KEY`. The API service processes the outbox every 30 seconds, submits through the configured Resend provider, records provider acceptance IDs, and retries failures with bounded exponential backoff (up to five attempts). Support administrators can inspect delivery state at `GET /api/v1/support/admin/email-outbox` and manually requeue permanently failed deliveries at `POST /api/v1/support/admin/email-outbox/{delivery_id}/retry`. A provider acceptance ID is not a delivery receipt; actual delivery/bounce webhooks remain provider-dependent.
