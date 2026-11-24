# KRA eTIMS and Tax Management

Master specification category: **19**

**Status: Partially implemented; not production accepted.**

The current increment adds tenant-scoped taxpayer and branch registration, OSCU/VSCU mode selection, OSCU device initialization with Fernet-encrypted CMC key storage, KRA tax types A–E, approved POS-product/GL-account item mappings, exact-decimal VAT calculations, immutable accounting/POS invoice tax snapshots, a durable idempotent eTIMS outbox, OSCU v2.0 sales submission and normalized receipt response handling, credit/debit note controls, VAT periods/workpapers, GL reconciliation and Finance workspace resources.

## API

All endpoints are under `/api/v1/tax`. See `apps/api/app/api/tax_management.py` and `apps/api/docs/STAGE_19_KRA_ETIMS_ACCEPTANCE.md` for request contracts and current acceptance boundaries.

## KRA integration boundary

KRA publishes OSCU/VSCU specifications and requires taxpayer service approval and integrator certification. The OSCU device-initialization endpoint follows the published OSCU specification; the taxpayer-specific approved route, KRA-issued device serial, sandbox access and latest onboarding pack remain required. The VSCU adapter, KRA purchase confirmation, credit/debit-note submission, code-list synchronization, QR rendering and KRA sandbox test evidence are not complete. The dispatch endpoint fails closed with HTTP 503 until that contract is implemented and internally approved. The durable outbox and normalized response-state helpers do not claim KRA connectivity. No receipt number, QR payload, provider acceptance, return filing or tax payment is fabricated. Ambiguous/non-success responses become unknown and cannot be retried blindly. Supplier input VAT is excluded until KRA purchase confirmation is implemented.

## Non-negotiable controls

- Organization and branch isolation enforced in application authorization and PostgreSQL RLS.
- Maker-checker approval for taxpayer, branch/till/device, tax code, tax note and tax-period review/lock.
- Effective-dated tax classifications and reviewed output/input tax GL mappings.
- Exact-decimal calculations; immutable source invoice snapshots and append-only transmission attempts.
- Unique source revision and transmission idempotency keys.
- A timeout is an unknown outcome; retries are released only after provider lookup confirms the original request was not received.
- Supplier input tax invoices are captured from payable accounting invoices and are not transmitted as the organization's sales invoices.
- Returns filing and tax payments remain separate workflows.

## Not yet accepted

Real KRA adapter/worker execution, KRA sandbox/UAT, provider result/QR verification, isolated PostgreSQL migration and RLS acceptance, browser UAT and finance/tax sign-off remain release blockers.
