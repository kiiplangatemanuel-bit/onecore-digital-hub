# Workforce and inventory lifecycle acceptance gate

**Status: in progress — source foundations exist; end-to-end acceptance is not yet evidenced.**
**Branch:** `fix/workforce-inventory-acceptance-gaps`

This register is an execution contract, not a claim that tests have passed. Run all database acceptance against disposable PostgreSQL with the production-equivalent RLS/runtime role. Do not run migrations or destructive tests against production.

## 1. People & Workforce

### Connected lifecycle

`candidate → screening/interviews → approved offer → authenticated offer acceptance → hire → pending onboarding → required onboarding tasks → independent employee activation → shifts/attendance/leave → approved payroll → payslips → payment batch/settlement → statutory remittance and accounting`

### Existing source foundations

- Recruitment/applicant tracking and interview outcomes are part of the HR workforce API.
- Offers are typed records; applicant acceptance is tied to the authenticated account email. Generic status changes cannot impersonate offer acceptance.
- Hiring requires an accepted, unexpired offer and creates the employee in `pending_onboarding`; employee access remains disabled until required tasks are completed and an independent activation occurs.
- Employee, leave, attendance, payroll rules, payroll runs and payslips are tenant/branch scoped.
- Approved attendance overtime and unpaid leave feed payroll snapshots. Approved one-off adjustments are applied once.
- Payroll maker-checker, immutable payslip snapshots, payment batches, external settlement confirmation and statutory schedules are present.
- Employee self-service payslip PDF access is limited to the linked employee and approved/paid payroll runs.

### Required acceptance cases

1. Recruitment: draft candidate, submit, screen, shortlist, interview, evaluate, reject/withdraw and reopen; verify audit history and branch access.
2. Offer: issue offer, applicant sees only their own offer, accept/decline with authenticated matching email, reject expired/duplicate/cross-tenant acceptance.
3. Hiring: reject hire without accepted offer, reject altered offer terms, reject wrong branch, replay idempotent hire, and verify exactly one employee/contract/onboarding record.
4. Onboarding: verify each required task, prevent activation while any required task is incomplete, prevent self-approval, activate only after independent approval.
5. Workforce: shift assignment and attendance clock validation, timezone/day-boundary, duplicate submission, overtime, leave overlap and independent approval.
6. Payroll: approved attendance only, approved leave/adjustments only, effective-dated statutory rules, proration, duplicate run protection and immutable snapshots.
7. Payslips/payments: PDF content and totals, employee-only download, no-store, forbidden role, wrong employee, wrong tenant/branch, payment-batch segregation, partial settlement and duplicate bank evidence.
8. Accounting: accrual, reversal-before-payment, settlement, statutory liability and remittance journals must balance and reconcile to source snapshots.
9. PostgreSQL: concurrent attendance, payroll-run, adjustment and payment-batch submissions; verify uniqueness/locking and no duplicate payroll, payslip or journal.
10. UI: complete the workflow without raw JSON editing; verify employee self-service and printable PDF on supported devices.

### Release blockers

- Verify current Kenya PAYE, NSSF, SHIF and Housing Levy source publications/effective dates and obtain HR/Finance approval; code-level URL validation is not statutory certification.
- Provider-side salary transfers and KRA/NSSF/SHA filing acknowledgements require provider/authority acceptance; a stored reference or generated schedule is not proof of transfer or filing.
- Execute the full migration chain and two-tenant/multi-branch RLS tests on disposable PostgreSQL.
- Complete payroll parallel runs, PDF extraction/permission checks, physical printing and HR/Finance UAT.

## 2. Inventory & Supply Chain

### Connected lifecycle

`requisition → review/approval → RFQ → quotation comparison/award → approved PO → inspected GRN → accepted stock batches → reservations/transfers/issues → POS sale/return → FIFO or weighted-average valuation → COGS/inventory/AP/bank reconciliation`

### Existing source foundations

- Procurement requisitions, RFQs/quotes, tiered PO approvals, inspected GRNs, supplier invoice matching, returns/credit notes, settlements and supplier statement reconciliation are documented in the API.
- GRN inspection accounts for every delivered unit as accepted or rejected; only accepted quantities enter stock.
- Receipt movement keys and several stock workflows are idempotent.
- Inventory supports batch/lot/serial/expiry, transfers, reservations, stocktakes, FIFO/weighted-average valuation and landed-cost allocation.
- Landed-cost supplier bills are held for AP approval/posting before capitalization into receipt batch valuation.
- POS checkout records server-priced sales, stock issues and tenders; accounting and settlement links have separate acceptance requirements.

### Required acceptance cases

1. Procurement: requisition submit/approve/reject, RFQ invitation/quote/award, PO tier approvals, creator self-approval denial, cancellation and amendment concurrency.
2. Receiving: partial deliveries, accepted/rejected quantities, inspection evidence, expiry/batch assignment, over-receipt denial, duplicate GRN and retry after rollback.
3. Stock: receive, issue, reserve, consume, release, expire, transfer, stocktake and approved adjustment; reconcile movement ledger to batch quantities by tenant, branch, warehouse and SKU.
4. Sales: multiple line/tender checkout, server-side price, confirmed payment, sale idempotency, final-unit concurrent checkout, return/refund limits and stock restoration.
5. Valuation: compare FIFO and weighted average with multiple receipts, partial issues, returns, expiry/write-off, legacy unbatched residuals and capitalized landed costs; prove valuation equals remaining receipt-layer cost.
6. Landed cost: value/quantity/equal allocation, rounding remainder, tax/freight/discount handling, AP draft versus posted state, independent capitalization, duplicate key, reversal and partially consumed receipt layers.
7. Accounting: reconcile procurement/AP and POS sale, inventory relief and COGS to balanced journals; prove that valuation reports alone do not post to the general ledger. POS source accounting includes a separate balanced COGS/inventory-relief journal with immutable sale-line-to-batch cost allocations and original-cost return reversal. Stage 12 extends the shared source-to-GL report to validate these allocations, quantities, journal lines, branch and date; it also includes capitalized landed cost in COGS. This is code-level implementation, not yet PostgreSQL/staging acceptance. Define equivalent posting contracts for stocktake adjustments, write-offs and transfers.
8. Concurrency: simultaneous GRN inspections, issue/reservation, transfers, returns, invoice allocation and landed-cost capitalization; prove no negative stock, double allocation or duplicate journal. Include FIFO/weighted-average batch cost allocation races and ensure stock movement, batch decrement and journal posting commit or roll back atomically.
9. Isolation: two organizations and multiple branches; deny cross-tenant and unauthorized branch reads/writes for suppliers, POs, GRNs, batches, stock, POS sales and valuation.
10. UI: guided forms for RFQs, multi-line requisitions/POs/GRNs, stock adjustments and landed costs; no advanced JSON editor for routine operations.

### Explicit known boundary

The inventory valuation endpoint remains a read-only value report. POS sale/return COGS postings are performed by the accounting POS service, but inventory acceptance remains blocked until source-to-GL reconciliation covers supplier GRNs/AP capitalization, stocktake adjustments, write-offs and transfer custody, and PostgreSQL concurrency/RLS evidence passes. Do not claim full inventory-to-GL acceptance before staging evidence.

## 3. Test evidence required before promotion

Attach a machine-readable JSON result and test-run metadata containing:

- repository commit SHA, migration head and PostgreSQL version;
- test case ID, tenant/branch fixture IDs (non-production), expected and actual results;
- created source IDs (candidate/offer/employee/payroll run/payslip; requisition/PO/GRN/batch/sale);
- journal IDs and debit/credit totals where applicable;
- idempotency/concurrency outcomes and RLS denial evidence;
- test command, runner, timestamp, pass/fail and sanitized failure output.

Promotion is blocked by any failed test, skipped test, empty CI job, missing PostgreSQL run, unresolved migration head, tenant/branch leak, unbalanced journal, duplicate financial/stock posting or unverified statutory/provider claim.


### Stage 12 inventory-to-GL implementation update

- Shared source reconciliation includes POS sale and return cost journals from immutable batch allocations.
- POS COGS now includes only approved/capitalized landed cost on a per-accepted-unit basis, matching the valuation basis.
- Added pure reconciliation tests for sale, return, one-cent variance and branch/quantity mismatch.
- Automated test execution, PostgreSQL RLS/concurrency and full staging acceptance are still pending.


### Stage 13 procurement source-reconciliation update

- The shared Finance source-to-GL report now checks inspected GRNs against accepted/rejected quantities, receipt batches, tenant/branch-owned warehouses and the append-only stock movement keyed to each accepted GRN line.
- Three-way matched supplier invoices are checked against their purchase-order lines, received quantities, unit prices, subtotal/tax total and explicit procurement-to-AP link. The AP invoice must be posted/settled for the source row to pass.
- Landed-cost bills are checked against immutable allocations to the exact accepted GRN lines and batches. Capitalization is accepted only after the linked AP invoice is posted, its journal exists, and its branch matches the receipt.
- Procurement source scans are bounded and report truncation; incomplete or pending records fail the report's readiness gate rather than being silently omitted.
- These adapters do not claim that the GRN itself posts a journal: the accepted stock receipt is a subledger event, while the matched supplier bill is the AP/GL event.
- Tests and disposable-PostgreSQL acceptance are not yet executed. Remaining work includes stocktake adjustment/write-off/transfer custody adapters, supplier settlement/bank evidence, costing-policy consistency, RLS and concurrency verification, and staging reconciliation.
