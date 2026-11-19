# Physical card-terminal acceptance gate

## Implemented software controls

- Organization/branch-scoped terminal configuration and POS entitlement checks.
- HTTPS-only provider adapter with exact hostname allowlist, public DNS validation, pinned IP, SNI preservation, redirects disabled, bounded response size and HMAC request signing.
- Idempotent transaction initiation, provider transaction status lookup, cancellation, signed webhook validation and amount/currency/merchant-reference/terminal-ID matching.
- POS tender remains unsettled while provider status is pending/unknown; the original sale is posted to accounting only after provider approval.
- Duplicate and mismatched callbacks are rejected or handled idempotently.

## Automated acceptance added

`apps/api/tests/test_card_terminal_dns.py` covers provider DNS and request transport protections.

`apps/api/tests/test_card_terminal_lifecycle.py` covers:
- exact provider transaction identity, amount and currency matching;
- pending response does not settle a POS tender or post the sale journal;
- approved response records the tender and posts the original sale once;
- webhook HMAC is bound to the exact raw request body;
- terminal lifecycle routes are registered.

These tests are added coverage; they have not been executed on the current branch in this session.

## Physical/provider acceptance still required

The current implementation is a generic HMAC/JSON gateway contract. It is not a certified adapter for a named Kenyan acquirer and does not prove a physical terminal is paired or online.

Before acceptance, obtain the selected acquirer's official sandbox API/SDK specification and credentials, then record:
1. Acquirer/provider name, model, terminal ID, firmware and merchant profile.
2. Terminal pairing and branch assignment using the provider-supported process.
3. Sandbox approved authorization, declined authorization, cancellation, timeout/unknown outcome, reversal and refund.
4. Provider status lookup and signed callback, including duplicate, delayed and out-of-order delivery.
5. Exact amount, currency, merchant reference, terminal identity and transaction ID checks.
6. POS sale/tender state and accounting journal posting only after provider confirmation.
7. Acquirer settlement report or statement matched to the POS payment and bank statement.
8. Device disconnect/reconnect, network loss, power interruption and recovery without duplicate charging.
9. Tenant/branch isolation, staff permissions, audit events and secret rotation.
10. Desktop/mobile browser and the supported terminal bridge/runtime.

## Release boundary

Do not label a physical terminal, acquirer or card-payment integration as supported until its vendor-specific adapter, sandbox evidence and real-device acceptance are complete. Do not run test charges on live merchant accounts without explicit approval. No PAN, CVV, PIN or track data may enter OneCore logs or records.
