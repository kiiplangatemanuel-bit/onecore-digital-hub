# Industry workflow implementation and acceptance evidence

**Implementation branch:** `feat/onecore-workflow-security-delivery`  
**Implementation PR:** [#25](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/25)  
**Acceptance baseline PR:** [#27](https://github.com/kiiplangatemanuel-bit/onecore-digital-hub/pull/27)

Implementation evidence is not customer acceptance. These categories remain **In progress** until staging, operational, integration and customer sign-off evidence is attached.

| Category | Current status | Implementation evidence | Automated evidence | Remaining acceptance gates |
|---|---|---|---|---|
| 9 — Pharmacy and Laboratory Management | In progress | Catalogue, prescriptions, FEFO batches/expiry, independent verifier, returns/quarantine/recall, controlled-drug traceability; lab orders, samples/custody, QC/calibration, analyzer results, critical alerts, validation/delivery; billing and GL reconciliation | `apps/api/tests/test_pharmacy_lab_operations.py`; `apps/api/tests/test_healthcare_accounting_and_admissions.py` | Provider sandbox, concurrent stock/GL reconciliation, PostgreSQL/RLS authorization, frontend workflow and customer UAT |
| 10 — Finance, SACCO, Microfinance and Chama | In progress | SACCO repayment subledger-to-GL posting, explicit account mapping, closed-period protection and repayment reconciliation | `apps/api/tests/test_sacco_loans.py`; migrations `0077` and `0078` | Disbursement GL, portfolio/interest/penalty reconciliation, bank/M-Pesa sandbox and UAT |
| 12 — Property Management | In progress | Tenant-scoped property registers and lifecycle; activating linked lease occupies its unit; termination/expiry releases it; branch ownership enforced | `apps/api/tests/test_industry_workflows.py` | Rent/deposit/utilities/arrears accounting, frontend, integration and UAT |
| 13 — Hotel Management | In progress | Reservation lifecycle synchronizes linked room reservation, check-in occupancy and check-out dirty-room state; cross-branch links rejected | `apps/api/tests/test_industry_workflows.py` | Folios/deposits, housekeeping execution, booking-provider sandbox and UAT |
| 14 — Restaurant Management | In progress | Reservation lifecycle synchronizes linked table states: available → reserved → seated → available | `apps/api/tests/test_industry_workflows.py` | Recipe/ingredient costing, kitchen ticket/order end-to-end, POS/payment/eTIMS sandbox and UAT |
| 15 — Services Management | In progress | Service catalogue, bookings, appointments, job cards, work orders, technicians, projects, tasks, quotations, contracts, recurring billing, support cases, equipment, service history, completion reports and feedback lifecycles | `apps/api/tests/test_industry_workflows.py` | Linked scheduling, technician capacity, quote-to-contract-to-invoice, analytics and UAT |

## Healthcare accounting and inpatient evidence

- Migration chain: `0077_sacco_loan_accounting_mapping` → `0078_sacco_repayment_general_ledger_link` → `0079_healthcare_accounting_bridge`.
- Migration `0079_healthcare_accounting_bridge.py` creates organization-scoped account mappings and immutable source-to-journal links, with forced tenant RLS and restricted grants.
- `app/services/healthcare_accounting.py` posts hospital invoices, pharmacy invoices (including COGS/inventory issue), laboratory invoices and invoice payments to shared accounting journals. It validates tenant/currency, distinct mapped accounts, account ownership/types, fiscal period and journal balance; source rows are locked before posting to serialize retries.
- Mapping configuration is tied to the organization's base currency and is immutable after GL postings exist.
- `GET /api/v1/healthcare/accounting/reconciliation/{resource_id}` checks source-to-journal linkage, posting type, journal state, branch and totals.
- `test_hospital_admission_transfer_and_discharge_end_to_end` exercises API admission, bed occupancy, cross-branch transfer rejection, valid transfer, discharge, bed release and duplicate-discharge rejection.
- Pharmacy reconciliation compares batch balances with the shared inventory movement ledger and checks pharmacy invoice GL totals including COGS. Laboratory reconciliation compares catalogue pricing, invoice count, validated sample/result state and exact posted journal totals.

## CI evidence and limitations

- At feature-branch commit `12aac785ac063af46e59b8fbf8328f2055434b58`, GitHub Actions backend CI passed **601 tests, 8 warnings** and frontend CI passed.
- On that commit, CI applied all Alembic migration heads to a clean PostgreSQL database, provisioned the restricted NOBYPASSRLS test role, passed backend API/migration/tenant-isolation tests, completed PostgreSQL backup/checksum/isolated-restore rehearsal, started the migrated API and passed the frontend API-client integration check.
- CI is isolated evidence only; it does not prove production migration, production backup restoration, live provider integration, monitoring alert delivery or customer UAT.
- No production deployment or production database migration is authorized by this implementation work.

## Acceptance exit criteria

Move a category to **Ready for UAT** only after backend/frontend suites, PostgreSQL/RLS authorization, migration upgrade/downgrade review, integration sandbox/retry/reconciliation, staging smoke tests, monitoring/backup recovery evidence and runbook review are attached. Move to **Accepted** only after dated customer UAT sign-off and defect disposition.
