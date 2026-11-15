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
| 13 — Hotel Management | In progress | Reservation lifecycle; linked room reservation, check-in occupancy and check-out dirty-room state; cross-branch links rejected | `apps/api/tests/test_industry_workflows.py`; hospital/healthcare-independent lifecycle regression coverage | Guest folios/deposits, housekeeping task execution, booking-channel sandbox, operational UAT |
| 14 — Restaurant Management | In progress | Reservation lifecycle synchronizes linked table states: available → reserved → seated → available; lifecycle changes remain branch-scoped | `apps/api/tests/test_industry_workflows.py` | Menu/recipe costing, ingredient stock depletion, kitchen ticket/order end-to-end and POS/payment/eTIMS sandbox, UAT |
| 15 — Services Management | In progress | Service catalogue, bookings, appointments, job cards, work orders, technicians, projects, tasks, quotations, contracts, recurring billing, support cases, equipment, service history, completion reports and feedback have registered lifecycle resources | `apps/api/tests/test_industry_workflows.py` | End-to-end linked scheduling, technician capacity, quote-to-contract-to-invoice workflow, service analytics and UAT |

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
