# OneCore Bank Adapter Registry

## Adapter framework

Bank API connections use the tenant-owned `bank_statement_api` provider assignment. The API resolves credentials by authenticated organization and provider key, decrypts them with organization-bound encryption context, and resolves the adapter by the registered `adapter_key`. Unknown keys remain `awaiting_adapter` and fail closed.

A bank adapter must normalize provider data into OneCore transaction records with booking date, description, bank reference and signed amount. Adapter calls must use HTTPS, strict host allow-lists, no redirects, bounded timeouts, redacted errors, tenant-scoped credentials, idempotent imports and audit evidence.

## Registered adapter: Stanbic Bank Kenya sandbox

Key: `stanbic_ke_mini_statement_v1`

Official portal: https://sandbox.stanbicbank.co.ke/

Published sandbox mini-statement endpoint:
`https://sandbox.connect.stanbicbank.co.ke/api/sandbox/fetchTransactions`

Published OAuth token endpoint:
`https://sandbox.connect.stanbicbank.co.ke/api/sandbox/auth/oauth2/token`

The adapter obtains an OAuth client-credentials token, then POSTs the exact bank-issued request body to the published sandbox endpoint. It normalizes transactions using explicit JSON-path mappings supplied from the subscribed API specification. The adapter does not guess account-number request fields or response field names. The registered host is pinned to `sandbox.connect.stanbicbank.co.ke`; redirects are disabled.

Required tenant configuration:
- `bank_name=Stanbic Bank Kenya`, `country=KE`
- `adapter_key=stanbic_ke_mini_statement_v1`
- `connection_mode=api`, `auth_type=oauth2_client_credentials`
- `statement_request`: exact request JSON copied from the subscribed Stanbic API product specification
- `response_mapping`: JSON paths for `transaction_date`, `description`, `reference`, and `amount`
- `transactions_path`: JSON path to the transaction array (defaults to `transactions`)

Required encrypted tenant credentials: `client_id` (Stanbic Client Key) and `client_secret` (Stanbic Client Secret).

Stanbic onboarding prerequisite: create a developer account, create an application, subscribe the application to the Account Mini Statements API product, and copy its exact request payload and response schema from the portal. The bank's guide describes the OAuth 2.0 token workflow and POST request process. The adapter cannot be marked externally sandbox-verified until a real tenant-owned sandbox credential set has completed a successful call.

## Other banks

KCB BUNI publicly describes account services, transaction statements, transaction status, reconciliation and notifications. Co-op Connect lists AccountFullStatement and AccountTransactions. These portals are discovery/onboarding evidence, not sufficient payload contracts. Do not activate KCB, Co-op, Equity/Jenga, NCBA or another institution until its official sandbox contract (authentication, endpoint, request/response schemas, signing, pagination, idempotency and callback rules) is reviewed and an adapter has passed contract tests.

Official portals:
- KCB BUNI: https://sandbox.buni.kcbgroup.com/devportal/
- Co-op Connect: https://developer.co-opbank.co.ke/devportal/

## Current test boundary

Unit tests use HTTPX MockTransport to verify Stanbic OAuth token handling, request routing, response normalization, duplicate transaction suppression, host restrictions and redacted failures. These are adapter contract tests, not a live bank sandbox test. A live test still requires an approved sandbox application, subscription, client credentials and the bank's exact request/response schema.

The workspace endpoint `POST /api/v1/workspace/integrations/bank-statement-preview` executes the tenant adapter and returns normalized preview rows. It does not silently import or post ledger entries. Staff review and the existing accounting statement import, matching and reconciliation lifecycle remain the accounting control boundary.

## Additional registered adapter: KCB BUNI Kenya

Key: `kcb_buni_ke_statement_v1`

Official onboarding guide: https://buni.kcbgroup.com/getting-started

KCB's official guide documents application consumer credentials, subscription to an API product, and OAuth token acquisition using POST form data `grant_type=client_credentials` with HTTP Basic authentication at `https://uat.buni.kcbgroup.com/token`. The exact statement endpoint and request/response schema are selected from the API product subscribed to in the BUNI portal. OneCore requires the bank-issued endpoint, exact request body and explicit response field mapping; the endpoint host is restricted to the official BUNI sandbox/UAT hosts.

Required encrypted tenant credentials: `client_id` (consumer key) and `client_secret`.

Co-op Connect lists AccountFullStatement and AccountTransactions, but public material retrieved so far does not expose the full auth, endpoint and payload contract. Co-op, Equity/Jenga, NCBA and other institutions remain `awaiting_adapter` until their official API packs are reviewed and contract tests pass.

Official KCB onboarding: https://buni.kcbgroup.com/getting-started
