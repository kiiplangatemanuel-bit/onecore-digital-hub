# Tenant Provider Runtime — Implementation Status

**Date:** 2026-11-25  
**Status:** IMPLEMENTED — UNVERIFIED; provider adapter integration remains in progress.  
**Change:** PR #488

## Implemented in this increment

- Company credentials are encrypted with AES-256-GCM by `integration_credentials.py`.
- Ciphertext uses a fresh random nonce and authenticated associated data containing both organization ID and provider key.
- The API workspace configuration response returns credential-presence metadata only. It does not return credential values or ciphertext.
- `organization_provider_runtime.py` resolves a provider only when it is assigned to the requested organization, then decrypts only that organization's provider ciphertext.
- Provider readiness is computed independently per provider. Missing values return `awaiting_configuration`; corrupted/unreadable ciphertext returns a safe `credential_error` state.
- The workspace integration list exposes readiness and missing field names, never secret values.
- Migration `0160_integration_awaiting_configuration.py` expands the database status constraint and has a downgrade that maps pending rows back to `configured`.
- Tests cover provider-specific required credential sets, missing credentials, tenant assignment isolation, readiness and migration ancestry.

## Provider contracts represented

| Provider | Required company variables currently modelled |
|---|---|
| M-Pesa Daraja | consumer_key, consumer_secret, shortcode, passkey |
| KRA eTIMS | taxpayer_pin, client_id, client_secret, device_serial, cmc_key |
| SHA | facility_code, client_id, client_secret, api_key |
| Co-operative Bank | client_id, client_secret |
| Generic bank statement API | client_id and client_secret only in API mode; statement-file imports do not require API credentials |

These are readiness contracts, not claims that each provider's official API authentication, callback, settlement or certification is complete. Provider contracts must be checked against the exact provider-issued integration specification before live use.

## Provider execution wiring added in the current increment

- M-Pesa STK collection, healthcare invoice collection, SACCO savings/loan collections, B2C POS refunds and OAuth verification now resolve mpesa_daraja for the authenticated organization. The existing platform-level M-Pesa emergency kill switch remains enforced. Request URL, OAuth credentials, shortcode, passkey, transaction type and callback base URL come from that organization's runtime. The platform subscription M-Pesa flow is not changed by this merchant adapter.
- KRA eTIMS OSCU initialization and sales invoice dispatch now resolve kra_etims. The existing platform-level eTIMS emergency kill switch remains enforced. The configured taxpayer PIN and device serial must match the organization's independently approved taxpayer and selected branch-device records. The OSCU endpoint is restricted to the official KRA sandbox host by default; production remains blocked. Device-generated CMC keys continue to be encrypted in the branch-specific KRA device record.
- SHA/AfyaLink now has a tenant-authenticated UAT token probe at POST /api/v1/healthcare/integrations/sha/verify-connection and a consent-gated patient eligibility lookup at POST /api/v1/healthcare/patients/{patient_id}/sha-eligibility. Eligibility is tenant/branch scoped, requires current sha_data_sharing consent, sends only the submitted patient identifier to the official UAT eligibility endpoint, and audits the lookup without logging identifiers or tokens. Preauthorization, claim creation/lines/preview/discharge/submit, claim status, remittance and source-to-GL reconciliation are not yet implemented.
- The organization integration UI now captures M-Pesa callback/base URL and transaction type, eTIMS environment/base URL, SHA base URL, and bank-specific endpoint metadata. The Vercel frontend mirror is synchronized.
- Bank statement CSV/MT940/CAMT.053 file import remains available without API credentials. Co-operative Bank and generic bank API modes deliberately remain awaiting_adapter: the Co-op Connect portal lists AccountFullStatement and AccountTransactions products, but each customer must subscribe/onboard and obtain its API-specific request/response contract. The code must not guess those contracts or claim that client credentials alone enable statement synchronization.

## Official provider references used

- SHA/AfyaLink integration flow documents POST /api/v1/tenants/token with client ID/secret and subsequent patient eligibility, benefit and claims APIs: https://hie-docs.dha.go.ke/docs/scenarios/overview
- SHA/AfyaLink preauthorization guide documents the UAT host and FHIR bundle flow: https://afyalink.dha.go.ke/sha-portal-api-integration
- Co-operative Bank's developer portal lists AccountFullStatement and AccountTransactions APIs and provides sandbox onboarding: https://developer.co-opbank.co.ke/devportal/

## Critical remaining implementation

- Existing provider execution paths still contain legacy platform-level environment setting reads. The M-Pesa merchant transaction paths, KRA eTIMS transmission/device initialization, SHA eligibility/remittance, and bank API synchronization must be refactored to call `require_organization_provider(db, membership.organization_id, provider_key)` and use its tenant-owned configuration.
- Do not use platform M-Pesa subscription collection credentials as a company's merchant collection credentials. The platform subscription flow remains a separate platform-owned integration.
- Do not introduce generic provider URLs or guess provider request/response formats. Use official provider documentation and sandbox credentials supplied by the company.
- Add verified adapter tests for M-Pesa auth, timeouts, retries, idempotency, callback signature/token validation, duplicate callbacks, uncertain outcomes and reconciliation; SHA token/eligibility/consent/claim flows; bank statement retrieval and normalization; and card-terminal tenant credential isolation.
- Complete all nine solution acceptance suites, including two-tenant and branch isolation, server-side permission denials, maker-checker approval bypass tests, audit checks and source-to-GL/bank reconciliation.
- Execute migrations and tests against isolated staging PostgreSQL and record evidence before any production release.

## Fail-safe behaviour

- Missing credentials must block only the operation that needs that provider; unrelated finance, inventory, workforce and industry workflows remain available.
- No provider is considered connected merely because credentials were saved.
- Sandbox verification must perform an actual provider probe and preserve evidence; manually recording an evidence reference is not itself a provider probe.
- Production configuration and live transactions remain blocked until separate certification, maker-checker approval, staging acceptance and explicit release approval.
- Never log or return plaintext credentials, access tokens, encryption keys or ciphertext.

## Verification state

- Source tests have been added for tenant runtime, M-Pesa source wiring, eTIMS source wiring, SHA UAT probe and bank adapter fail-closed behaviour, but have not been executed successfully in this environment.
- The GitHub Actions frontend verification job currently fails before exposing step details (`steps: null)); a retry was queued and also failed without step diagnostics.
- No backend test success is claimed.
- No production database, live Render service, production secret or provider endpoint was changed or contacted.


## Provider-neutral bank configuration

- Organizations configure any bank or licensed financial institution through one provider-neutral bank_statement_api profile; a Co-operative Bank-specific integration is not required.
- The profile captures bank name, country, statement format, connection mode, HTTPS base URL, authentication type and registered adapter key. Bank-issued token, accounts, transactions and statements endpoint paths can be stored as non-secret configuration.
- Statement-file mode supports CSV, MT940, CAMT.052, CAMT.053 and CAMT.054 without API credentials.
- API mode can represent OAuth 2.0 client credentials, API key, mutual TLS, signed requests or a bank-defined contract. A typed adapter key does not activate execution: a verified, registered adapter for the bank's official contract is required.
- Because banks have different onboarding, signing, certificate, consent and payload contracts, unverified integrations remain awaiting_adapter instead of pretending one generic endpoint works for every bank.
