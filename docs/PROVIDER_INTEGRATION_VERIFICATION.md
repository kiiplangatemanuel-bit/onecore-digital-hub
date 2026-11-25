# Provider-specific integration verification

## Status semantics

Environment configuration or encrypted company credentials are not proof of provider connectivity. Company credentials are stored per organization and provider using authenticated AES-256-GCM encryption. The API exposes only whether credentials are saved, never their values. Missing provider credentials leave only that provider connection in an awaiting-configuration state; core workflows must not claim provider success. `public_provider_status()` reports `status=configured_unverified` when a provider is enabled and its required environment values are present. It reports `connectivity_status=not_verified` and `connectivity_verified=false` until a provider-specific probe or sandbox transaction has actually succeeded. A configured provider is never labelled `ready`.

## Provider matrix

| Provider | Current verification path | What it proves | Still required |
|---|---|---|---|
| Safaricom Daraja M-Pesa | `POST /api/v1/integrations/mpesa/verify-connection` | Official HTTPS host/config validation and successful client-credentials OAuth; no payment is initiated | Sandbox STK collection, B2C payout, callbacks, receipt uniqueness, timeout/retry, settlement and ledger reconciliation |
| eTIMS | Configuration status only | Required environment variables are present | KRA-approved API contract, authentication probe, invoice submission, receipt/QR verification, cancellation/credit note and sandbox acceptance |
| SHA | Configuration status only | Required environment variables are present | Official SHA provider contract, authentication, eligibility/claim submission, response/callback verification and reconciliation |
| Bank / Cooperative Bank | Configuration status only | Required environment variables are present | Authorized bank API specification, OAuth/signature handshake, statement import, transaction status, callback/receipt verification and reconciliation |
| Email | Configuration status only | SMTP host and sender are configured | Authenticated SMTP handshake, send to controlled test mailbox and delivery/bounce receipt |
| SMS | Configuration status only | Provider base URL and API key are configured | Provider-specific authentication, sandbox send, delivery receipt and retry behavior |
| WhatsApp | Configuration status only | Provider base URL and token are configured | Provider-specific authentication, approved template send, delivery/read receipts and webhook signature verification |
| AI / object storage | Configuration status only | Required environment variables are present | Model/provider handshake or signed storage write/read/delete test in a disposable bucket |

## Safe verification rules

- The Daraja connection probe is a non-transactional OAuth GET and never initiates a charge or payout.
- Run payment, tax, health, bank, SMS and WhatsApp acceptance only against the provider's sandbox/test tenant unless an explicit production go-live approval exists.
- Never put API secrets in source control, browser variables, test output, audit detail or provider status responses.
- Every money-moving workflow must remain pending/unknown until a provider callback or independently imported settlement evidence confirms the outcome.
- A successful authentication probe is not a successful end-to-end integration. Record separate evidence for request, provider response, callback, receipt, ledger posting and reconciliation.

## External inputs required for remaining providers

Supply the official provider sandbox base URLs and API specifications, approved test merchant/account identifiers, test recipient numbers or mailboxes, webhook callback allowlists, and credentials through the approved secret store. Do not substitute invented endpoints or generic credentials. Cooperative Bank integration requires the bank-authorized API documentation and sandbox onboarding.
