# Shared integrations and tenant-branded communications

## Ownership boundaries
- OneCore's existing platform M-Pesa Daraja configuration remains the collection route for OneCore subscription payments. It is separate from company customer collections.
- Superadmin configures shared email, SMS, WhatsApp and AI provider credentials once through the platform integrations API. Credential values are Fernet-encrypted before persistence and never returned by read APIs.
- Each organisation can store its own Daraja credentials separately for its customer collections. Company production activation remains approval-gated.
- Organisations own their brand profile and versioned email/SMS/WhatsApp templates. Templates are tenant-scoped and explicitly published.

## API
- GET/PUT /api/v1/admin/platform/integrations/credentials: platform shared-provider credential management.
- PUT /api/v1/workspace/integrations/mpesa_daraja/credentials: organisation-owned M-Pesa credential storage.
- GET/PUT /api/v1/workspace/communication/brand: organisation brand profile.
- GET/POST /api/v1/workspace/communication/templates and POST /{id}/publish: versioned tenant templates.

## Key management
Set one root INTEGRATION_CREDENTIALS_ENCRYPTION_KEY on the existing Render API service. Generate a Fernet key with python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())". This is a single encryption root key, not a provider credential. Back it up in the approved secret manager. Losing it makes stored credentials undecryptable; rotation requires a controlled re-encryption migration.

## Honest delivery boundary
This increment implements secure credential storage/resolution APIs and tenant brand/template lifecycle. It does not yet wire every existing SMS/email/WhatsApp delivery worker to resolve these rows and render tenant templates. Nor does it prove provider connectivity, Meta template approval, verified sender domains, or delivery receipts. These remain explicit integration tasks before branded messages can be accepted as end-to-end complete.


## Worker credential resolution
The existing email and SMS/WhatsApp workers resolve shared provider credentials through the API-only internal route GET /api/v1/internal/integrations/runtime/{provider_key}.

- Worker authentication: INTEGRATION_WORKER_TOKEN, a long random value configured on both the existing API service and existing delivery worker process.
- Worker API URL: INTEGRATION_WORKER_API_BASE_URL, set to the HTTPS base URL of the existing OneCore API.
- The worker database role remains unable to read provider credential tables. The API grants a transaction-local RLS read context only after validating the worker bearer token.
- Shared SMS accepts base_url, api_key, sender_id, and optional provider (twilio or generic_rest).
- Shared WhatsApp accepts base_url, access_token (or token) and phone_number_id.
- Shared email currently uses the existing Resend-compatible adapter with api_key and optional from_email.

Configure INTEGRATION_CREDENTIALS_ENCRYPTION_KEY, INTEGRATION_WORKER_TOKEN, and INTEGRATION_WORKER_API_BASE_URL on the existing Render API service and the delivery worker process where applicable. Do not expose these values to browsers or organisation admins. Keep legacy provider environment variables during staged cutover; remove them only after provider acceptance and delivery tests.

The organisation template editor and publication lifecycle are implemented. Automatic rendering of organisation templates into every business event (invoice, receipt, payroll, POS and all notification types), company-specific sender-domain verification, WhatsApp approved-template submission, consent/preferences, and end-to-end provider receipts remain separate acceptance work. Do not represent these as complete based solely on template CRUD or worker credential resolution.
