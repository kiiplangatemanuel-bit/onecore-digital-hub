# Industry workflow implementation and acceptance evidence

**Branch:** `feat/onecore-workflow-security-delivery`  
**PR:** [#25](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/25)  
**Evidence policy:** implementation presence and CI are not customer acceptance. No category below is marked accepted or production-ready without staging, operational and customer sign-off evidence.

## Evidence snapshot

| Category | Current status | Implemented workflow evidence | Automated evidence | Remaining acceptance gates |
|---|---|---|---|---|
| 9 — Pharmacy and Laboratory Management | In progress | Pharmacy catalogue, batches/expiry, FEFO dispensing, independent verifier, returns/quarantine/recall, controlled-drug traceability; lab orders, samples/custody, QC/calibration, analyzer results, critical alerts, validation/delivery; billing and GL reconciliation | `apps/api/tests/test_pharmacy_lab_operations.py`; `apps/api/tests/test_healthcare_accounting_and_admissions.py` | Provider sandbox evidence, full inventory/GL reconciliation under concurrent load, branch/tenant PostgreSQL RLS tests, customer UAT |
| 10 — Finance, SACCO, Microfinance and Chama | In progress | SACCO loan repayment subledger-to-general-ledger posting, explicit account mapping, closed-period protection and repayment reconciliation | `apps/api/tests/test_sacco_loans.py`; migration `0077_sacco_loan_accounting_mapping.py` and `0078_sacco_repayment_general_ledger_link.py` | Loan disbursement GL coverage, full portfolio/interest/penalty reconciliation, bank/M-Pesa sandbox proof, customer UAT |
| 12 — Property Management | In progress | Tenant-scoped property registers and lifecycle transitions; activating a linked lease occupies its unit, terminating/expiring it releases the unit; linked records must remain in the same branch | `apps/api/tests/test_industry_workflows.py` | Rent invoice/payment integration, deposit/utilities/arrears reconciliation, frontend and UAT evidence |
| 13 — Hotel Management | In progress | Reservation and room lifecycle; housekeeping and maintenance room-state synchronization; folio charges, guest deposits, deposit application and deposit refunds post balanced, idempotent journals; folio ledger fields are append-only (draft PRs #50 and #53) | `apps/api/tests/test_industry_workflows.py` (new regression cases added; latest CI failed and logs were unavailable) | Cash/card/M-Pesa guest settlement and refunds, folio-to-invoice reconciliation, M-Pesa guest STK callback settlement, folio invoice/eTIMS handoff, booking-channel sandbox, PostgreSQL concurrency/RLS, staging smoke tests and customer UAT |
| 14 — Restaurant Management | In progress | Branch-scoped reservation/table lifecycle; recipe-based ingredient depletion and kitchen-ticket lifecycle; served orders can link only to a fully paid POS sale with a posted POS-to-GL journal before settlement; menu items and quantities must match mapped POS inventory sale lines; restaurant returns route through shared POS refund/stock/GL controls (draft PRs #51 and #54) | `apps/api/tests/test_industry_workflows.py` (new regression cases added; latest CI failed and logs were unavailable) | Item-level menu-to-POS product mapping, refunds/voids, KRA eTIMS OSCU/VSCU sandbox onboarding/certification and transmission, food-safety temperature/allergen/recall controls, lot-level traceability, waste/stock reconciliation, PostgreSQL concurrency/RLS, staging smoke tests and customer UAT |
| 15 — Services Management | In progress | Branch-safe linked service relationships and technician capacity; accepted quotations convert to contracts; active contracts can generate recurring receivable invoices and balanced revenue/tax journals; bounded retry/backoff, invoice/payment/journal reconciliation and maker-checker contract amendments are implemented (draft PRs #52 and #55) | `apps/api/tests/test_industry_workflows.py` (new regression cases added; latest CI failed and logs were unavailable) | Payment collection/reconciliation, schedule cancellation/proration and retries, customer notifications, service analytics, PostgreSQL concurrency/RLS, staging smoke tests and customer UAT |

## Healthcare accounting and inpatient evidence

- Migration chain: `0077_sacco_loan_accounting_mapping` → `0078_sacco_repayment_general_ledger_link` → `0079_healthcare_accounting_bridge`.
- `0079_healthcare_accounting_bridge.py` creates organization-scoped healthcare account mappings and immutable source-to-journal links, and enables/forces tenant RLS for the new tables.
- `app/services/healthcare_accounting.py` posts hospital invoices, pharmacy invoices (including COGS/inventory issue), laboratory invoices and invoice payments to shared accounting journals. Posting checks organization/currency, mapped account ownership/type, fiscal period, journal balance and idempotent source linkage.
- Healthcare accounting mapping is explicitly configured against the organization's base currency; mappings cannot be changed after posting evidence exists.
- `GET /api/v1/healthcare/accounting/reconciliation/{resource_id}` checks source-to-journal linkage, posting type, journal state, branch and totals.
- Verified SACCO loan disbursements now have a read-only `/api/v1/sacco/loan-disbursements/{id}/general-ledger-reconciliation` endpoint. It compares principal-receivable debit and cash-clearing credit with the linked posted journal, approved principal, branch, source reference and value date. Automated tests cover matched and tampered journals plus cross-tenant and cross-branch denial; this is implementation evidence, not live bank/M-Pesa settlement or customer acceptance.
- `test_healthcare_admission_transfer_and_discharge_end_to_end` exercises admission, bed occupancy, cross-branch transfer rejection, valid transfer, discharge, bed release and duplicate-discharge rejection through the API.
- Pharmacy stock reconciliation compares batch balances with the shared inventory movement ledger and checks each pharmacy invoice's GL journal. Laboratory billing reconciliation compares catalogue pricing, invoice count, validated sample/result state and the posted journal's exact debit/credit total.

## CI evidence and limits

- At feature-branch commit `12aac785ac063af46e59b8fbf8328f2055434b58`, GitHub Actions backend CI completed successfully with **601 passed, 8 warnings**; frontend CI also completed successfully.
- On that commit, CI applied all Alembic migration heads to a clean PostgreSQL database, provisioned the restricted NOBYPASSRLS test role, passed backend API/migration/tenant-isolation tests, completed PostgreSQL backup/checksum/isolated-restore rehearsal, started the migrated API and passed the frontend API-client integration check.
- CI uses isolated test infrastructure. It is not evidence of a production migration, production backup restoration, live external-provider integration, monitoring alert delivery, or customer UAT.
- No production deployment or production database migration is authorized by this work.

## Exit criteria

A category may move to **Ready for UAT** only after its relevant backend/frontend suites, PostgreSQL/RLS authorization checks, migration upgrade and downgrade review, integration sandbox/retry/reconciliation tests, staging smoke tests, monitoring/backup recovery evidence and runbook review are attached. It may move to **Accepted** only after dated customer UAT sign-off and defects disposition.


## Latest hospitality and services implementation snapshot — 2026-11-15

The following draft pull requests add implementation evidence but do not change category acceptance status:

- Hotel folio accounting: [PR #53](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/53) adds charge, deposit and deposit-application journals, an append-only folio statement and idempotent posting. It includes the preceding hotel housekeeping/maintenance increment from [PR #50](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/50).
- Restaurant checkout: [PR #54](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/54) adds the paid-POS-sale and posted-ledger gate to restaurant order settlement. It includes the recipe stock depletion and kitchen-ticket increment from [PR #51](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/51).
- Services billing: [PR #55](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/55) adds accepted quotation-to-contract conversion and recurring receivable invoice generation. It includes the technician capacity and branch-link increment from [PR #52](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/52).

### Current verification and release gate

- Regression tests have been added to the feature branches, but they have not been verified as passing. The latest backend and frontend GitHub Actions jobs for these draft PRs completed with failure. The available job metadata did not expose step details, and the job-log download returned `BlobNotFound`; therefore the cause is unresolved and must not be attributed to the new tests without logs.
- The Vercel check reports the free daily deployment limit (more than 100 deployments in 24 hours). This is a deployment quota failure, not evidence of an application test result.
- The Render workspace has the production API service only. No isolated staging API or PostgreSQL database is provisioned. The checked-in staging Blueprint uses paid persistent resources and requires explicit cost approval before its first sync.
- CI's disposable PostgreSQL backup/checksum/restore rehearsal is historical automation evidence only. A production-backup restore into an isolated recovery target has not been evidenced.
- No dated customer UAT approval or defect-disposition record has been supplied.

Hotel, Restaurant and Services therefore remain **In progress**. Release acceptance remains a separate gate: green backend/frontend CI, reviewed migration and PostgreSQL tenant/branch RLS evidence, deployed staging smoke and end-to-end tests, isolated recovery restore evidence, operational runbooks/monitoring, and dated customer approval are all required before any category can be marked accepted.


## Follow-on increments — 2026-11-15

Additional draft implementation branches and pull requests now extend the above work:

- [PR #57](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/57): hotel cash/card/bank guest settlement with partial balance updates, double-entry journals, provider-reference checks and idempotent replay. M-Pesa guest callback integration remains separate.
- [PR #59](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/59): services recurring invoice retry/backoff, payment-allocation and journal reconciliation, and maker-checker contract amendments.
- [PR #58](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/58): CI trigger and diagnostics correction. It expands pull-request workflows to stacked feature branches and persists step outcomes/log artifacts.

Restaurant POS follow-on changes are included in [PR #54](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/54): item/quantity mapping to POS inventory lines and returns routed through the shared POS return, refund and stock-reintegration workflow.

### CI and release constraints
- The GitHub Actions jobs for PR #58 still report failure with null `logs_url` and null `steps`; the job-log endpoint returns `BlobNotFound`. The application-level failing command cannot yet be established. Do not infer a test failure or merge based only on the generic job conclusion.
- The Render workspace currently has one production web service on the Free plan, tracking `feat/import-onecore-backend`. There is no Render PostgreSQL or Key Value instance and no staging service. The staging Blueprint requires paid persistent resources; provisioning remains blocked pending review and explicit cost approval.
- No isolated production-backup restoration evidence or dated customer UAT approval has been supplied.
- KRA states that OSCU/VSCU system-to-system integration requires development, sandbox testing, vetting and certification. A code adapter or local test does not establish KRA certification or production eTIMS acceptance.

Hotel, Restaurant and Services remain **In progress**. Release acceptance remains separate and requires green CI, PostgreSQL tenant/branch/RLS verification, staging end-to-end evidence, isolated recovery restore evidence, operational monitoring and dated customer approval.
