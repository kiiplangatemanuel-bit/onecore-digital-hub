# OneCore Hardware and Payment Terminal Integration

## Purpose and support model

OneCore supports a configurable hardware integration architecture. Hardware compatibility is a tested combination of model, firmware, connection type, operating system, browser/runtime and driver/bridge version—not a promise that every Bluetooth or USB device works with every browser.

The current POS backend has a trusted terminal registry and a peripheral command queue. The API queues and authenticates commands; it does **not** itself operate a USB, Bluetooth, serial or network printer. A signed local bridge/driver or a provider-supported native SDK is required for physical I/O.

## Supported integration patterns

| Device | Preferred connection | Integration pattern | Acceptance evidence |
|---|---|---|---|
| Office printer | OS print service, USB or LAN | Browser print dialog or managed print agent | Test page, correct paper size, duplex/color options |
| Receipt printer | USB, Ethernet or supported Bluetooth | Local bridge with model-specific driver/ESC-POS profile | Receipt layout, cutter, paper-out, reconnect |
| Cash drawer | Printer kick port or approved I/O adapter | Explicit bridge command after successful cash sale | Open pulse, drawer status where available, audit |
| Barcode scanner | Keyboard wedge, USB HID or supported camera | Input capture with validation | SKU scan, invalid code, focus behavior |
| Card terminal | Provider-approved LAN/USB/Bluetooth SDK | Provider adapter and terminal pairing | Sandbox authorization, decline, timeout, reversal, settlement |
| Biometric reader | Vendor SDK/service | Dedicated identity adapter; no raw biometric data in browser | Consent, template protection, match failure, revocation |

Bluetooth printing is not universally exposed by browser APIs. Web Bluetooth availability and device characteristics vary by browser and operating system; many receipt printers expose proprietary Bluetooth serial profiles not accessible to Web Bluetooth. For these devices use a supported Android/Windows local bridge or vendor SDK. Browser printing through the OS print service remains the fallback for ordinary printers.

## Device registration and lifecycle

1. Administrator verifies the physical device model, serial number, firmware, supported interface and vendor documentation.
2. Register the device against the correct organization and branch; assign a clear human-readable label and allowed capabilities.
3. Approve registration with an authorized manager. Issue a high-entropy one-time device credential and store only its hash server-side.
4. Install the signed bridge from a trusted release source. Configure only the registered device ID and allowed driver profile.
5. Pair locally using the operating system/vendor process. Never store Bluetooth pairing PINs in OneCore records.
6. Run a non-financial test command and verify command acknowledgement, result, timestamp and device health.
7. Bind POS operations to the authorized cashier/shift and branch where required.
8. Rotate credentials on schedule and revoke immediately when a device is lost, replaced, compromised or transferred.

Device commands must be allow-listed, tenant/branch scoped, short-lived, idempotent where possible and auditable. The bridge must reject arbitrary shell commands, unapproved file paths, arbitrary network destinations and commands for another tenant/device. Use TLS, signed bridge releases, least privilege and bounded retry/backoff.

## Peripheral command lifecycle

Expected command states: queued → delivered → completed or failed. Each command needs a unique ID, device ID, capability, validated payload, expiry, creation actor and audit event. Acknowledgements must bind to the authenticated device and exact command. Duplicate acknowledgements must be idempotent. Expired or revoked commands must not execute. Failed print jobs may be retried only after checking whether the physical output already occurred; otherwise duplicate receipts can be printed.

The local bridge should expose a health heartbeat (bridge version, driver profile, device connection and last successful test) without collecting unnecessary personal data. Do not expose raw device credentials in logs or admin screens.

## Card payment terminal adapter

Card processing must be a provider-specific adapter; there is no universal card-terminal protocol. Implement an interface with provider name, environment (sandbox/live), terminal registration, supported transaction types, currency/amount validation, initiation, status query, cancellation/reversal, signed webhook/callback verification and reconciliation.

Minimum transaction lifecycle:
1. Create a OneCore payment intent with a unique idempotency key, organization, branch, sale/invoice, amount and currency.
2. Check permission, entitlement, amount limits and terminal assignment server-side.
3. Send the request to the configured provider SDK/API using server-held credentials or an approved terminal bridge.
4. Show the customer-facing terminal prompt only after provider acknowledgement.
5. Treat the result as pending until an authenticated provider response or status query confirms it.
6. Verify provider transaction ID, merchant/terminal ID, amount, currency, status and callback signature; reject replayed or mismatched callbacks.
7. Commit the confirmed result once, link it to the original sale and record an immutable audit event.
8. Reconcile provider settlement statements independently. Support declines, timeouts, uncertain outcomes, reversals, refunds and duplicate callback delivery.

Never store PAN, CVV, PIN, track data or other sensitive authentication data in OneCore. Use provider-hosted/terminal entry and tokenized references. PCI scope and certification must be assessed with the acquirer/provider. Do not claim PCI compliance merely because card data is not visible in the browser.

## Configuration model

Store non-secret organization preferences such as device label, branch, device type, connection type, driver profile, paper width, character set, receipt template, default printer, enabled capabilities and test status. Store provider credentials only in the server's secret manager. Store secret references/credential IDs—not plaintext keys—in database configuration.

Suggested adapter capabilities:
- `print.receipt`, `print.document`, `drawer.open`, `scanner.read`, `terminal.authorize`, `terminal.status`, `terminal.cancel`, `terminal.refund`.
Grant capabilities individually; a printer must not inherit payment-terminal privileges.

## Physical acceptance test matrix

For every supported model/firmware/OS/bridge version, record:
- pairing, reconnect after reboot, disconnect and revocation;
- receipt/PDF output, Unicode/Kiswahili characters, long lines, QR/barcode and paper width;
- paper-out, cover-open, jam, cutter failure, duplicate command, timeout and power loss;
- USB unplug/replug, Bluetooth range loss, LAN outage and IP change;
- command acknowledgement lost after successful physical output;
- terminal approved, declined, cancelled, timed out, provider unavailable and unknown/pending outcome;
- duplicate/out-of-order callbacks, amount/currency mismatch, replay and reversal;
- branch/tenant isolation, least privilege, device token rotation and revoked-device rejection.

Record device model, firmware, operating system, browser/runtime, driver/bridge version, test date, operator, results and evidence. A model is supported only after this matrix passes on real hardware.

## Current release boundary

The backend queue and device registry are not a substitute for a shipped, signed, installed and tested hardware bridge. The existence of generic card tender records is not a live card-terminal integration. Do not advertise a device model or card provider as supported until its adapter, credentials, sandbox UAT and physical acceptance evidence are complete.


## Configurable card-terminal adapter contract

The POS workspace now supports organization/branch-scoped terminal configuration and a provider-confirmed card lifecycle. The server-side provider registry is configured with the secret environment variable \`ONECORE_CARD_TERMINAL_PROVIDERS\`, a JSON object keyed by provider name. Each provider entry contains:
- \`base_url\`: HTTPS API origin;
- \`allowed_hosts\`: exact hostname allowlist; the base URL host must match;
- \`api_key\`, \`api_secret\`, \`merchant_id\`: server-only credentials;
- optional \`create_path\`, \`status_path\`, \`cancel_path\` overrides.

The default provider contract uses \`POST /v1/transactions\`, \`GET /v1/transactions/{transaction_id}\` and \`POST /v1/transactions/{transaction_id}/cancel\`. Requests use an HMAC-SHA256 signature over the HTTP method, relative path, timestamp and canonical JSON body, plus an idempotency key. Redirects and non-HTTPS/non-allowlisted provider hosts are rejected. Provider responses and signed webhooks must include transaction ID, status, amount, currency, merchant reference and terminal ID. OneCore rejects mismatched amount/currency/terminal/reference and records a payment as settled only on provider-confirmed approval.

Configure a terminal through the authenticated POS workspace after the provider is configured. Endpoints are \`POST/GET /api/v1/pos/card-terminals\`, \`POST /api/v1/pos/payments/{id}/terminal/authorize\`, \`GET /api/v1/pos/payments/{id}/terminal/status\`, \`POST /api/v1/pos/payments/{id}/terminal/cancel\`, and the provider callback \`POST /api/v1/pos/card-terminals/webhook/{provider}\`. Provider credentials are never stored in the tenant record or sent to the browser.

This is a configurable HMAC/JSON gateway adapter contract, not a claim that every Kenyan acquirer or physical card machine implements the same protocol. A production acquirer requires its own vendor-specific adapter or a provider-side compatibility gateway, sandbox credentials, callback registration and successful approval/decline/timeout/reversal/settlement UAT before it is advertised as supported.


## POS receipt dispatch

When a sale is committed from a shift bound to an approved POS device, the backend queues a receipt-printer command in the same database transaction as the sale and accounting link. The local bridge polls with its device-scoped token and acknowledges success/failure. Commands expire after 24 hours. An offline or failed printer does not roll back a committed sale; administrators must inspect the device command monitor and avoid blind retries because a physical print can succeed even if its acknowledgement is lost.


## Provider adapter configuration

The generic adapter expects ONECORE_CARD_TERMINAL_PROVIDERS entries with base_url, exact allowed_hosts, api_key, api_secret, merchant_id and optional relative authorize/status/cancel/refund/refund-status paths. The API now supports provider-side card-terminal refund initiation and refund-status lookup against the original provider-confirmed payment, with maker-checker separation, amount/currency caps, idempotency and provider identity validation. Card/bank refunds outside this configured terminal adapter still remain pending until an authorized user records genuine acquirer/bank confirmation. Requests are HTTPS-only, host-allowlisted, redirect-rejected and HMAC-signed over method + path + timestamp + canonical JSON body. This is an internal compatibility contract, not a claim of compatibility with a named Kenyan acquirer. Before production, map the selected acquirer's official protocol, certificate requirements, callback signature, terminal pairing and reversal/settlement flows into a dedicated adapter and pass sandbox certification.
