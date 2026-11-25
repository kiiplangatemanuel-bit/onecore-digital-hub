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
