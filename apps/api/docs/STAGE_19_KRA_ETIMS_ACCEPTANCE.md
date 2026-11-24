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
- Database uniqueness for source invoice revisions and eTIMS transmission idempotency; immutable snapshot source values and immutable attempt request evidence with one-way outcome transitions.
- Durable eTIMS outbox records, attempt history, concurrency-safe claim helper, direct OSCU v2.0 sales submission, normalized receipt response application, unknown-outcome state and retry release only after provider-confirmed non-receipt.
- Credit/debit note records linked to KRA-accepted original sales invoices, cumulative credit limits and independent approval. KRA note submission remains outstanding.
- VAT period workpapers, output/input tax breakdown, period review/lock controls and GL tax-account reconciliation.
- Finance workspace resources for taxpayer registration, branches/devices, tax codes, invoice snapshots, credit/debit notes, transmission queue, VAT periods, reports and reconciliation.
- Finance entitlement mapping, API route registration and focused regression tests.

## Official KRA integration references

- KRA OSCU Specification Document v2.0: https://www.kra.go.ke/images/publications/OSCU_Specification_Document_v2.0.pdf
- KRA eTIMS System-to-System Integration: https://www.kra.go.ke/business/etims-electronic-tax-invoice-management-system/learn-about-etims/etims-system-to-system-integration

The public OSCU specification identifies the device initialization endpoint `/selectInitOsdcInfo`, sales submission endpoint `/saveTrnsSalesOsdc`, and success response fields for current/total receipt number, internal data, receipt signature and control-unit time. The implementation initializes an internally approved OSCU device, stores its CMC key encrypted, builds a validated sales payload from explicit tax/item mappings, submits it to the environment-specific KRA host and persists returned receipt evidence. The QR payload is not synthesized because the returned receipt data needs the approved KRA QR rendering rules.

## KRA sales integration boundary — still blocked

The exact taxpayer-authorized KRA onboarding path, current OSCU/VSCU technical contract/version, approved endpoint, authentication/signing rules, device registration contract, provider query/callback semantics and sandbox credentials have not been supplied or internally approved.

For that reason:
- Sales dispatch is enabled only when `INTEGRATION_ETIMS_ENABLED=true`, the approved OSCU taxpayer/branch/device is initialized, the sandbox host matches the configured environment and the encrypted CMC key is available. Production dispatch additionally requires `ETIMS_ALLOW_PRODUCTION=true`.
- Non-success or ambiguous provider responses are recorded as `unknown`; no blind retry is allowed. The public OSCU v2.0 document does not provide a generic invoice-status lookup for this flow, so provider reconciliation must be performed before an internal retry release.
- VSCU adapter, KRA purchase confirmation, KRA credit/debit-note submission, KRA code-list synchronization and approved QR rendering are not yet implemented.
- The outbox state-machine helpers accept only normalized results from a future internally approved adapter; they are not a KRA callback endpoint.
- No KRA receipt, invoice number, QR payload, acceptance or rejection is fabricated. OSCU success receipts are stored using the provider-returned counters, internal data, signature and timestamp; no QR is generated until the official rendering rule is confirmed.
- Credit/debit notes can only be created against an invoice that has a real accepted KRA result and receipt; note transmission still requires the authorized adapter.
- No live invoices, KRA filings or tax payments have been submitted.

## Remaining implementation and acceptance work

1. Complete KRA sandbox acceptance of OSCU initialization and `/saveTrnsSalesOsdc` for accepted/rejected invoices, and implement provider reconciliation for unknown outcomes.
2. Implement KRA purchase transaction search/confirmation for supplier invoices, credit/debit-note submission and official QR rendering.
3. Synchronize KRA-managed tax/item/unit code lists and validate the manual mapping records against those lists.
4. Implement VSCU if selected by the taxpayer.
5. Register the OSCU adapter in the existing integration registry and implement the internal outbox worker schedule with lease recovery, bounded retries, provider lookup and dead-letter/operations visibility.
6. Run KRA sandbox acceptance for accepted/rejected invoice, duplicate dispatch, timeout after dispatch, provider reconciliation, confirmed-not-received retry and receipt persistence.
7. Complete end-to-end POS/accounting/AP source-to-tax-to-GL reconciliation, including KRA purchase confirmation, note submission and official receipt/QR verification.
8. Run Alembic upgrade, downgrade/re-upgrade, RLS forced-policy checks, branch-scope checks, concurrency tests and restore tests against an isolated PostgreSQL 17 staging database.
9. Run frontend build, browser UAT and finance/tax owner sign-off.
10. Promote only after CI, sandbox, staging and independent Kenyan tax review evidence are green.

## Production safety

No production database migration, production credential, Render deployment, Vercel deployment, live KRA sales invoice, filing or payment was performed by this branch. The production Supabase database was inspected read-only and reports Alembic revision `0150_bos_commercial_catalogue`; Stage 19 migration `0151_kra_etims_tax_management` has not been applied. The OSCU initialization route can contact only the explicitly configured KRA endpoint and remains disabled by default through INTEGRATION_ETIMS_ENABLED=false. The Stage 19 migration is a proposed Alembic migration and must be tested in isolated staging before any release approval.
