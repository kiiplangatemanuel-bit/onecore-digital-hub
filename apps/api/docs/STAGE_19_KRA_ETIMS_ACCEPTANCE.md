# Stage 19 — KRA eTIMS and Tax Management

**Status: PARTIALLY IMPLEMENTED — NOT ACCEPTED FOR PRODUCTION.**

Implementation branch: `feat/bos-kra-etims-tax-stage19`
Draft PR: [#476 — Stage 19 KRA eTIMS](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/476)

## Implemented in this increment

- Tenant-scoped taxpayer PIN, legal name, VAT registration and effective date records with independent submit/review controls.
- Tenant/branch-scoped KRA branch, till and device registration with maker-checker approval, OSCU device initialization against the configured HTTPS KRA endpoint, and Fernet-encrypted per-device communication keys.
- Effective-dated tax codes with KRA classification labels, standard-rated/zero-rated/exempt/out-of-scope treatments, inclusive/exclusive calculation mode, exemption evidence and output/input GL mappings.
- Independent tax-code approval and overlap prevention for versions of the same tax code.
- Exact-decimal VAT calculation service with half-up currency rounding.
- Immutable tax invoice snapshots sourced from posted receivable/payable accounting invoices and posted POS sales. Supplier input invoices use the tenant supplier's stored KRA PIN and are not sent as outgoing sales invoices.
- Database uniqueness for source invoice revisions and eTIMS transmission idempotency; immutable snapshot source values and append-only attempt evidence.
- Durable eTIMS outbox records, attempt history, concurrency-safe claim helper, normalized provider-response application, unknown-outcome state and retry release only after provider-confirmed non-receipt.
- Credit/debit note records linked to KRA-accepted original sales invoices, cumulative credit limits and independent approval.
- VAT period workpapers, output/input tax breakdown, period review/lock controls and GL tax-account reconciliation.
- Finance workspace resources for taxpayer registration, branches/devices, tax codes, invoice snapshots, credit/debit notes, transmission queue, VAT periods, reports and reconciliation.
- Finance entitlement mapping, API route registration and focused regression tests.

## Official KRA integration references

- KRA OSCU Specification Document v2.0: https://www.kra.go.ke/images/publications/OSCU_Specification_Document_v2.0.pdf
- KRA eTIMS System-to-System Integration: https://www.kra.go.ke/business/etims-electronic-tax-invoice-management-system/learn-about-etims/etims-system-to-system-integration

The public OSCU specification identifies the device initialization endpoint `/selectInitOsdcInfo`, sales submission endpoint `/saveTrnsSalesOsdc`, and the success response fields for current/total receipt number, internal data, receipt signature and control-unit time. The implementation initializes an approved OSCU device and stores its CMC key encrypted; the normalized receipt handler stores only provider-returned receipt evidence.

## KRA sales integration boundary — still blocked

The exact taxpayer-authorized KRA onboarding path, current OSCU/VSCU technical contract/version, approved endpoint, authentication/signing rules, device registration contract, provider query/callback semantics and sandbox credentials have not been supplied or internally approved.

For that reason:
- `POST /api/v1/tax/transmissions/{id}/dispatch` deliberately returns HTTP 503 and does not make a speculative network call. The OSCU device-initialization route is implemented, but the sales submission adapter and VSCU adapter are not.
- The outbox state-machine helpers accept only normalized results from a future internally approved adapter; they are not a KRA callback endpoint.
- No KRA receipt, invoice number, QR payload, acceptance or rejection is fabricated.
- Credit/debit notes can only be created against an invoice that has a real accepted KRA result and receipt; note transmission still requires the authorized adapter.
- No live invoices, KRA filings or tax payments have been submitted.

## Remaining implementation and acceptance work

1. Confirm the taxpayer's approved OSCU or VSCU path from the KRA portal. Validate the public OSCU v2.0/VSCU v2.0 contract against the latest onboarding pack. Complete the sales transaction adapter, invoice payload, payment-type mapping, KRA response/QR evidence and reconciliation lookup; VSCU adapter remains outstanding.
2. Register the adapter in the existing integration registry and implement the internal outbox worker schedule with lease recovery, bounded retries, provider lookup and dead-letter/operations visibility.
3. Run KRA sandbox acceptance for accepted/rejected invoice, duplicate dispatch, timeout after dispatch, query/reconcile, confirmed-not-received retry, credit note, debit note and response persistence.
4. Complete end-to-end POS/accounting/AP source-to-tax-to-GL reconciliation, including real KRA receipt and QR verification.
5. Run Alembic upgrade, downgrade/re-upgrade, RLS forced-policy checks, branch-scope checks, concurrency tests and restore tests against an isolated PostgreSQL 16 staging database.
6. Run frontend build, browser UAT and finance/tax owner sign-off.
7. Promote only after CI, sandbox, staging and independent Kenyan tax review evidence are green.

## Production safety

No production database migration, production credential, Render deployment, Vercel deployment, live KRA sales invoice, filing or payment was performed by this branch. The production Supabase database was inspected read-only and reports Alembic revision `0150_bos_commercial_catalogue`; Stage 19 migration `0151_kra_etims_tax_management` has not been applied. The OSCU initialization route can contact only the explicitly configured KRA endpoint and remains disabled by default through INTEGRATION_ETIMS_ENABLED=false. The Stage 19 migration is a proposed Alembic migration and must be tested in isolated staging before any release approval.
