# OneCore Bank-Neutral Integration Standard

## Product decision

OneCore must not be coupled to one bank. All company bank connections use the single `bank_statement_api` provider profile. The old `cooperative_bank` catalogue entry is legacy metadata only; it is not the preferred setup path for new organisations.

## Organisation configuration

Each organisation configures its own bank profile:
- Bank/institution name and ISO country code.
- Connection mode: statement-file import or bank API.
- Statement formats: CSV, MT940, ISO 20022 CAMT.052, CAMT.053, CAMT.054, or the bank's documented JSON format.
- API base URL and bank-issued account, transaction and statement endpoints.
- Authentication: OAuth 2.0 client credentials, API key, mutual TLS, signed request, or bank-defined authentication.
- A registered adapter identifier tied to the exact institution, country, API version and contract revision.
- Tenant-owned credentials and certificates, encrypted and bound to the organisation and provider key.

## Shared execution contract

Adapters normalize bank-specific payloads into OneCore's canonical account, transaction, statement and payment-status models. The accounting and reconciliation workflows consume only normalized records. They must preserve source transaction identifiers, currency, amount, booking/value dates, references, balances, pending/posted state and raw-source evidence hash.

## Security and control requirements

- Resolve the profile using the authenticated organisation and branch context.
- Never fall back to another tenant's credentials or platform credentials.
- Enforce HTTPS, endpoint allow-listing, certificate validation, request signing and bank-specific OAuth scopes as applicable.
- Store secrets encrypted; never return or log secrets, access tokens, certificates or private keys.
- Use idempotency keys and deduplicate bank transactions by institution/account/source identifier.
- Apply maker-checker approval to payment initiation and production activation.
- Verify webhook signatures and replay protection; reconcile asynchronous and uncertain outcomes.
- Record audit events and provider delivery/health evidence without exposing sensitive data.
- Keep statement-file import available independently of API connectivity.

## Adapter certification gate

A configured bank profile is not a connected bank. API execution remains disabled until an adapter for that exact bank contract has passed sandbox tests for authentication, account discovery, statement retrieval, pagination, normalization, errors, retries, duplicate handling, callbacks and reconciliation. No generic endpoint or authentication flow may be guessed. Production requires separate certification and approval.

## Acceptance coverage

Test at least two different bank adapters and two tenants in isolated PostgreSQL. Verify tenant and branch isolation, credential separation, account authorization, duplicate statement imports, pagination, currency handling, source-to-GL reconciliation, audit evidence, approval bypass denial, timeout/retry behaviour and safe failure when an adapter is absent.
