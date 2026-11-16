# External integration setup

All provider integrations are disabled by default. `.env.example` lists supported configuration keys. Environment variables are not a substitute for provider onboarding, legal authority, certification or UAT.

| Provider | Environment prefix | Notes |
|---|---|---|
| M-Pesa | `MPESA_` + `INTEGRATION_MPESA_ENABLED` | STK Push/C2B/B2C as contracted; verify callbacks, idempotency and settlement reconciliation. |
| KRA eTIMS | `ETIMS_` + `INTEGRATION_ETIMS_ENABLED` | Use current authorized OSCU/VSCU method and approved credentials. |
| SHA/DHA AfyaLink | `SHA_` + `INTEGRATION_SHA_ENABLED` | Facility/provider onboarding and approved scopes required; health data is restricted. |
| Banks | `BANK_` + `INTEGRATION_BANK_ENABLED` | Bank-approved API/file exchange and reconciliation. |
| Email/SMS/WhatsApp | respective prefixes | Consent, opt-out, templates, provider limits and delivery callbacks. |
| AI | `AI_` + `INTEGRATION_AI_ENABLED` | Tenant-aware routing, cost caps, data policies and model/version logs. |
| Object storage | `S3_` + `INTEGRATION_OBJECT_STORAGE_ENABLED` | Private buckets by default; signed URLs; never expose tenant files on public CDN. |

Implement a class conforming to `IntegrationAdapter` for each provider. Keep request signing, token refresh, provider payload mapping, callback verification, retries, dead-letter handling and reconciliation inside the adapter/service boundary. Do not return secret values from API endpoints.

## Support attachment malware scanning

Support attachments use private S3-compatible object storage and are quarantined after upload. When automated scanning is enabled, the API streams each object to a private ClamAV `clamd` service using `INSTREAM`. Configure `SUPPORT_ATTACHMENT_SCANNING_ENABLED=true`, `CLAMAV_HOST`, `CLAMAV_PORT` (default `3310`) and `CLAMAV_TIMEOUT_SECONDS` (default `30`). A clean verdict is required before a download URL can be issued; infected files are rejected. Scanner timeouts, connection errors and malformed responses fail closed and leave files quarantined. Keep the scanner reachable only from the API network, never expose TCP 3310 publicly, and keep virus signatures updated. Production startup validation rejects object-storage enablement unless automated scanning is enabled and a scanner host is configured.


## Safaricom Daraja environments and go-live controls

Use the official sandbox host for development:

- `MPESA_BASE_URL=https://sandbox.safaricom.co.ke`
- `MPESA_ALLOW_LIVE_TRANSACTIONS=false`

Safaricom production uses `https://api.safaricom.co.ke`. The backend accepts only these two HTTPS hosts. Requests to the production host are rejected unless `MPESA_ALLOW_LIVE_TRANSACTIONS=true` is explicitly set after sandbox UAT, callback/replay protection, reconciliation and business go-live approval. The flag defaults to false. Do not enable it merely because production endpoint URLs or credentials have been issued.

The current OneCore Daraja adapter implements:
- OAuth client-credentials token retrieval.
- STK Push collections for POS, healthcare invoices and SACCO loan repayments.
- B2C payouts for POS refunds and the connected supplier payout workflow.
- Token-bound STK/B2C callbacks with amount/reference validation, duplicate protection and controlled ledger posting.
- M-Pesa statement matching and reconciliation through the settlement workflow.

The following Safaricom products/endpoints supplied for the OneCore production account are not yet implemented as application workflows: C2B v1/v2 URL registration and validation/confirmation callbacks, STK Push Query, Transaction Status query/result callbacks, Account Balance, Reversal, B2B, Dynamic QR Code, and Bill Manager Generic API. Each requires payload validation, role/permission checks, callback/result correlation, idempotency rules, audit events and provider UAT before activation.

Production endpoint catalogue supplied for the OneCore Daraja account:

| Product | Production endpoint |
|---|---|
| OAuth | `GET /oauth/v1/generate?grant_type=client_credentials` |
| STK Push | `POST /mpesa/stkpush/v1/processrequest` |
| STK Push Query | `POST /mpesa/stkpushquery/v1/query` |
| C2B v1 | `POST /mpesa/c2b/v1/registerurl` |
| C2B v2 | `POST /mpesa/c2b/v2/registerurl` |
| Transaction Status | `POST /mpesa/transactionstatus/v1/query` |
| Account Balance | `POST /mpesa/accountbalance/v1/query` |
| B2C | `POST /mpesa/b2c/v1/paymentrequest` |
| Reversal | `POST /mpesa/reversal/v1/request` |
| B2B | `POST /mpesa/b2b/v1/paymentrequest` |
| Dynamic QR | `POST /mpesa/qrcode/v1/generate` |
| Bill Manager | `POST /v1/billmanager-invoice/v1/billmanager-invoice/{operation}` |

Do not put Daraja credentials in the frontend, source control, logs or chat. Keep the consumer key/secret, shortcode, passkey, B2C initiator and Safaricom-encrypted security credential in Render secrets. Keep production and sandbox credentials separate. Live transactions must remain disabled until sandbox acceptance evidence and business authorization are recorded.
