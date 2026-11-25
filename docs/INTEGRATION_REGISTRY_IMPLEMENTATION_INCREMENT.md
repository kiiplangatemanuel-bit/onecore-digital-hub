# Integration Registry and Organization Integration Management

**Increment:** Dedicated integration governance foundation  
**Status:** In progress; the first catalogue, assignment, sandbox-evidence and production-approval APIs/UI exist, but provider-specific connectivity and release acceptance are not complete  
**Owner surfaces:** Superadmin platform administration and Organization Admin workspace  
**Canonical frontend:** `src/` (mirror to `apps/web/` only through the repository's frontend sync workflow)  
**Backend:** `apps/api/` FastAPI + SQLAlchemy + Alembic

## Problem statement

The current Superadmin `GET /api/v1/admin/platform/integrations/overview` is an environment-variable readiness summary for a small fixed set of providers. It is not a provider catalogue, does not manage provider lifecycle, and explicitly does not prove connectivity. The current Organization Admin UI contains an integration section that writes generic `Record` resources through `/api/v1/platform/programme`; this is not a dedicated provider assignment/configuration contract and can show an empty list when no generic records exist. The older and deployed frontend mirrors have drifted, so the canonical route must be changed first and then synchronized.

## Goals

1. Give Superadmin a complete, searchable provider catalogue with provider metadata, supported capabilities, global enablement, sandbox/production policy, approval state, health evidence, organization assignments, webhook/callback status, and audit history.
2. Give each Organization Admin an Integrations workspace listing only providers made available to that organization by Superadmin, with safe non-secret configuration, company-supplied credential variables encrypted at rest, environment selection, branch scope, connection-test requests, lifecycle requests, and scoped event/health history.
3. Keep configuration, credential references, provider verification, production certification, and actual provider execution as distinct states. Never label a provider connected merely because environment variables or a secret reference exist.
4. Preserve current Superadmin login, MFA challenge/session enforcement, platform-role authorization, organization profile, memberships, branch scope, subscriptions, entitlements, and existing business records.
5. Make changes additive and reversible. No production database migration, data rewrite, destructive backfill, or production rollout is authorized by this increment until review gates pass.

## Provider catalogue seed

Catalogue entries are metadata, not proof of a live integration. Initial categories and provider identifiers:

- Payments: `mpesa_daraja`, `card_terminal`, `bank_transfer`, `cooperative_bank`
- Tax/statutory: `kra_etims`, `sha`
- Banking/reconciliation: `bank_statement_api`
- Communications: `email_resend_smtp`, `sms`, `whatsapp_cloud`
- Storage/documents: `s3_compatible_storage`
- Hardware: `receipt_printer_bridge`, `barcode_scanner`, `pos_peripheral_bridge`
- Identity/security: `external_identity_provider`
- Developer/partner: `external_api`, `outbound_webhooks`
- AI: `ai_model_provider`

Each entry must declare category, display name, supported capabilities, supported environments, credential-reference requirements, documentation/help link where available, and whether OneCore has a real adapter. Do not imply that a catalogue entry has a working adapter until an adapter contract and provider-specific sandbox evidence exist.

## Authorization and tenancy contract

- Superadmin routes remain under the existing platform-admin authentication dependency and `require_platform_permission` checks. Read, catalogue-write, assignment-write, certification, and audit permissions are distinct.
- Do not change Superadmin sign-in, MFA, session invalidation, platform role assignment, or MFA policy as part of this increment.
- Organization routes use the authenticated active membership and organization context. Every read/write filters by that membership's organization ID; branch-scoped configuration additionally validates the selected branch against membership branch scope.
- An organization may configure only provider entries assigned/enabled for it by Superadmin. Organization Admin cannot publish a provider globally, bypass certification, or mark production active.
- Never return secret values, raw tokens, private keys, ciphertext, or credential-manager payloads. Store company-supplied provider credentials only as AES-256-GCM authenticated ciphertext bound to the organization and provider, using `INTEGRATION_CREDENTIALS_ENCRYPTION_KEY`; retain optional opaque secret-manager references. Reject secret-like keys recursively from ordinary configuration.
- Audit all catalogue changes, assignments, configuration changes, certification decisions, lifecycle transitions, test attempts/results, and credential-reference rotations. Audit records are append-only from these interfaces.
- No cross-tenant list/query, client-supplied organization ID authority, or browser-side authorization is permitted.

## Proposed additive data model (subject to schema review)

Use normalized tables rather than overloading the generic `records` table:

1. `integration_providers`: stable provider key, category, display metadata, capabilities, supported environments, adapter key, catalogue status, version and timestamps.
2. `organization_integration_assignments`: provider ID, organization ID, permitted environments, branch scope policy, enabled state, approval metadata, unique organization/provider pair.
3. `organization_integrations`: assignment ID, organization ID, display label, provider account reference, environment, opaque secret-manager reference, safe config, AES-GCM credential ciphertext, lifecycle status, version, created/updated actor and timestamps.
4. `integration_verification_events`: organization/provider/integration references, test type, result, sanitized diagnostics, provider request/correlation ID, verified timestamp and actor. Never persist secrets or sensitive payloads.
5. `integration_webhook_events` (only if existing webhook event storage cannot satisfy the requirements): provider, organization, signature-verification result, idempotency key, delivery/reconciliation state and timestamps. Payload retention and encryption require a separate review.

The migration must be additive, have explicit indexes/unique constraints/FKs, and include PostgreSQL RLS policies for organization-owned rows. Platform catalogue rows must be readable only through authorized platform API paths; organization-owned rows must be inaccessible cross-tenant even if a caller guesses an ID. The exact policy strategy must be reconciled with OneCore's current runtime DB role and tenant context mechanism before writing the migration.

## Current implementation snapshot and remaining API contract

### Superadmin
- `GET /api/v1/admin/platform/integrations/catalog`
- `POST /api/v1/admin/platform/integrations/catalog` and `PATCH .../{provider_id}` (catalogue governance only)
- `GET /api/v1/admin/platform/integrations/assignments?organization_id=...`
- `PUT /api/v1/admin/platform/integrations/assignments/{organization_id}/{provider_id}`
- `GET /api/v1/admin/platform/integrations/health` and scoped verification/audit history

### Organization Admin
- `GET /api/v1/workspace/integrations` — only the active organization’s assignments and configuration summaries
- `POST /api/v1/workspace/integrations` — configure an assigned provider using safe metadata, optional secret-manager reference and encrypted company credential variables
- `PATCH /api/v1/workspace/integrations/{id}` — update safe config/reference under policy
- `POST /api/v1/workspace/integrations/{id}/test` — enqueue or run a bounded provider-specific verification
- `POST /api/v1/workspace/integrations/{id}/production-request` — request approval; never directly activate production
- `GET /api/v1/workspace/integrations/{id}/events` — tenant-scoped sanitized history

The first governance routes are implemented in `apps/api/app/api/integration_registry.py`: catalogue GET/POST/PATCH, organization assignments GET/PUT, registry health, organization integration instance listing, reviewed sandbox evidence recording, and separate production request/approval. The Organization Admin UI can save provider-specific company variables; the API encrypts them with AES-256-GCM before database persistence and returns only a boolean indicating whether credentials are saved. Ciphertext is bound to the organization ID and provider key. The generated `INTEGRATION_CREDENTIALS_ENCRYPTION_KEY` must be configured on the existing API service before any company enters credentials. These are not yet provider connectivity tests, and the encrypted variables are not proof that provider adapters consume or validate them. Existing generic programme resources were not destructively reinterpreted or migrated.


## Evidence-based status for this increment

- The normalized catalogue, organization assignment, organization configuration and verification-event tables already exist through the integration registry migration/model layer. Additive migration `0159_org_integration_credentials_ciphertext` adds nullable encrypted credential storage without rewriting existing rows.
- Sandbox-enabled providers can be assigned so organizations can configure them before production certification.
- Superadmin can create a provider in `draft`, enable it for sandbox, record a reviewed sandbox evidence reference, certify the provider with a certification reference, and separately approve an organization's production request.
- The production approval endpoint requires a passed sandbox evidence event, provider-level certification, provider availability and an opaque secret-manager reference. It never returns the secret value.
- The sandbox evidence endpoint records a human-reviewed result and explicitly returns `provider_probe_performed: false`. A provider-specific adapter must still perform the actual network or file-format test before the evidence can honestly be called a connectivity acceptance.
- A bank-agnostic `bank_statement_api` catalogue entry accepts `camt053`, `mt940` or `csv` formats and either statement-file or HTTPS-adapter configuration. This is an adapter setup contract, not a claim that any bank's live API is connected. Each bank's official documentation, sandbox access and credential onboarding are still required for a live adapter.
- Existing `developer_webhooks` APIs already provide tenant-scoped endpoint management, delivery history, bounded retries, manual retry and audit events. The provider registry UI does not yet provide a unified webhook drill-down for all provider types.
- Provider health summarizes catalogue and recorded verification state. It deliberately reports live connectivity as `not_asserted` when no adapter probe has run.

### Remaining before production acceptance

- Implement provider-specific sandbox probes and adapter contracts (including generic bank adapter implementations for the actual bank interfaces selected by each organization).
- Connect provider webhook deliveries to a unified registry UI drill-down without widening tenant visibility.
- Test catalogue and lifecycle authorization, secret rejection/serialization, tenant isolation, branch restrictions, evidence ordering and production approval against disposable PostgreSQL.
- Run the root frontend and `apps/web` builds, backend test suite and POS bridge idempotency tests in CI; complete staging end-to-end and physical-device acceptance.

## Lifecycle model

Catalogue: `draft -> review -> published -> deprecated/retired`.

Organization assignment: `unassigned -> assigned -> enabled/disabled`.

Configuration: `draft -> sandbox_configured -> sandbox_verified -> production_requested -> production_certified -> production_active -> rotating/disabled`.

A state transition requires server-side permission, valid prior state, evidence, reason, actor, and audit entry. Production activation requires explicit Superadmin approval plus provider-specific certification and a successful provider test. A generic HTTP 200 or credential-presence check is not sufficient.

## Frontend requirements

- Superadmin Integrations tab: category/search filters, provider cards/table, capability and adapter status, environment policy, configured-vs-verified status, assignment counts, certification queue, webhook/health and audit drill-down.
- Organization Admin: dedicated Integrations section/navigation entry, assigned-provider catalogue, configured instances, sandbox/production badges, branch scope, test result, production request workflow, sanitized event history, clear empty/loading/error/forbidden states.
- Do not show a provider as connected without a provider-specific verification event. Do not display raw credential references if they reveal internal secret-manager paths; show masked/labelled reference metadata.
- Preserve existing Organization Profile, module entitlement, branch, membership, subscription and audit interfaces.

## Required tests and release gates

### Backend unit/API tests
- Platform permissions: delegated role without integration permission is denied; Root/platform role with the relevant permission is allowed.
- Existing privileged login/MFA/session tests remain unchanged and pass.
- Tenant A cannot list, read, mutate, test, or infer Tenant B integration IDs or event records.
- Organization Admin cannot access unassigned providers, alter global catalogue state, enable production, or bypass approval.
- Branch-scoped membership cannot configure or inspect integrations outside allowed branches.
- Secret-like values are rejected at every nested config depth; response serialization never includes secret values.
- Lifecycle transitions, two-person certification where required, idempotency, audit coverage, sanitized errors and retry bounds.
- Provider test results distinguish unavailable, invalid credentials, timeout, sandbox verified, and production verified; no fake success adapters.

### Database/migration tests
- Alembic single-head check and upgrade from current production revision in a disposable PostgreSQL database.
- Fresh database upgrade and downgrade/rollback behavior where supported.
- RLS tests executed as the actual restricted runtime role, not table owner/superuser.
- Existing organization, membership, branch, profile, subscription, entitlement, records and audit rows remain byte-for-byte logically unchanged by migration.
- Backup/restore rehearsal in isolated staging before any production application.

### Frontend and end-to-end tests
- Superadmin tab loads catalogue and filters; actions enforce API permissions.
- Organization Admin sees only assigned providers and correct branch scope.
- Configure sandbox -> run real provider-specific test -> view sanitized evidence.
- Production request -> Superadmin review/certification -> activation only after evidence.
- Existing Superadmin login/MFA, Organization Profile save, member/branch management and tenant switching continue to work.
- Root `src/` and `apps/web/` mirror are synchronized and production build passes.

## Rollout and non-goals

- Implement in a feature branch and draft PR; use isolated test/staging PostgreSQL only.
- Review migration SQL, RLS policies, API permissions, secret handling and rollback before merge.
- Do not run migrations against the production database in this increment.
- Do not enable live payment, tax, statutory, bank, SMS or AI traffic by default.
- Do not claim all listed providers are implemented. Adapter readiness is tracked independently per provider.
- Production deployment and migration require a separate explicit release gate with backup, migration owner, rollback reference, CI evidence and acceptance sign-off.
