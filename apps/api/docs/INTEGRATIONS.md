# External integration setup

All provider integrations are disabled by default. `.env.example` lists supported platform-level configuration keys. Organization-owned bank, eTIMS, SHA and other provider variables are entered in the organization Integrations workspace and encrypted by the API using `INTEGRATION_CREDENTIALS_ENCRYPTION_KEY` (64 hex characters representing 32 random bytes). The key is configured only on the existing API service. Company credentials are never returned to the browser, included in audit details or stored in ordinary JSON configuration. Environment variables and saved credentials are not a substitute for provider onboarding, legal authority, certification or UAT.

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

Support attachments use private S3-compatible object storage and are quarantined after upload. The API streams each object to a private ClamAV `clamd` service using `INSTREAM`. Configure `SUPPORT_ATTACHMENT_SCANNING_ENABLED=true`, `CLAMAV_HOST`, `CLAMAV_PORT` (default `3310`) and `CLAMAV_TIMEOUT_SECONDS` (default `30`). A clean verdict is required before a download URL can be issued; infected files are rejected. Scanner timeouts, connection errors and malformed responses fail closed and leave files quarantined.

### Docker Compose

The API's Compose stack starts ClamAV by default. Run `docker compose up --build` from `apps/api/`; no optional scanner profile is needed. Compose sets `CLAMAV_HOST=clamav`, enables scanning by default, and waits for the ClamAV health check before starting the API. The daemon is reachable only on the Compose private network; do not publish TCP port 3310. The first start can take several minutes while ClamAV initializes and downloads signatures.

You can override the scanner host, port, timeout and scanning flag through the Compose environment. Do not set scanning to false in production when object storage is enabled. The API deliberately rejects files when the scanner is unavailable, times out, returns an invalid response, or reports malware.

### Separate production deployments

When the API and scanner are deployed separately (for example, on Render), deploy ClamAV as a continuously running private service on a network reachable from the API, then set `CLAMAV_HOST` to its private hostname and `CLAMAV_PORT=3310` on the API. Do not expose the daemon to the public internet. A sleeping/free web service is not a reliable ClamAV worker; use an always-on scanner host with sufficient memory and CPU. Confirm network reachability and a successful clean/infected test before enabling object-storage uploads. The repository configuration does not provision this external service automatically.

Production startup validation rejects object-storage enablement unless automated scanning is enabled and a scanner host is configured. Keep virus signatures updated and monitor scanner health.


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


### Production Render environment checklist

The API currently reads the existing settings below:

- `INTEGRATION_MPESA_ENABLED`
- `MPESA_BASE_URL`
- `MPESA_ALLOW_LIVE_TRANSACTIONS` (must remain false until explicit production acceptance)
- `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`
- `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_TRANSACTION_TYPE`
- `MPESA_CALLBACK_URL`
- `MPESA_INITIATOR_NAME`, `MPESA_SECURITY_CREDENTIAL`
- `MPESA_B2C_RESULT_URL`, `MPESA_B2C_TIMEOUT_URL`

The configuration schema and sample environment file also reserve dedicated callback settings for C2B, B2B, transaction-status, account-balance, reversal and Bill Manager. These callback variables are preparatory: configure them only after the corresponding API routes have been implemented and deployed. Do not register callback URLs with Safaricom before their HTTPS endpoints return the required response contract.

Production must use production Daraja credentials and the official `https://api.safaricom.co.ke` base URL. Never reuse sandbox consumer credentials, shortcode, passkey, initiator or security credential. B2C/B2B/transaction-status/balance/reversal operations require a Safaricom API initiator and the matching encrypted security credential and operator permissions. Keep these values secret in Render.

Set explicit HTTP timeouts and ensure the backend service is on a paid always-on instance suitable for receiving provider callbacks; do not use a sleeping/free web service for production payment callbacks. Confirm the public callback URLs are reachable over HTTPS, with no login redirect, browser challenge or IP restriction that blocks Safaricom.

Safaricom documents Transaction Status as asynchronous and as a secondary reconciliation path when callbacks are missing. A successful HTTP acceptance response is not proof that the underlying M-Pesa transaction completed; correlate the later result callback to the stored intent and update ledgers only after a validated final result.


The public integration registry reports `configured_unverified` when required environment values are present. It does not perform a network handshake and must not be treated as a provider health check, successful transaction, certification or customer acceptance. Connectivity remains `not_verified` with `connectivity_verified: false` until provider-specific sandbox probes and transaction/callback reconciliation are implemented and evidenced.
