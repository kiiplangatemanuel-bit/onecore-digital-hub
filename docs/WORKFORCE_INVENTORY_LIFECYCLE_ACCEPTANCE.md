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
7. Accounting: reconcile procurement/AP and POS sale, inventory relief and COGS to balanced journals; prove that valuation reports alone do not post to the general ledger. Current POS source journal builder posts tenders, discounts, gross revenue and output tax; it does not add batch-cost-derived COGS and inventory relief lines. This is a confirmed implementation gap, not a passed acceptance item. Add immutable sale-line-to-batch cost allocations and an idempotent balanced COGS/inventory journal (with return reversal) before claiming full stock-to-GL integration. Define equivalent posting contracts for stocktake adjustments, write-offs and transfers.
8. Concurrency: simultaneous GRN inspections, issue/reservation, transfers, returns, invoice allocation and landed-cost capitalization; prove no negative stock, double allocation or duplicate journal. Include FIFO/weighted-average batch cost allocation races and ensure stock movement, batch decrement and journal posting commit or roll back atomically.
9. Isolation: two organizations and multiple branches; deny cross-tenant and unauthorized branch reads/writes for suppliers, POs, GRNs, batches, stock, POS sales and valuation.
10. UI: guided forms for RFQs, multi-line requisitions/POs/GRNs, stock adjustments and landed costs; no advanced JSON editor for routine operations.

### Explicit known boundary

The inventory valuation endpoint calculates a value report; it does not post to the general ledger. The procurement documentation also identifies incomplete tax/freight/discount/landed-cost accounting treatment and PostgreSQL concurrency acceptance as release risks. Do not claim full inventory-to-GL acceptance until source-specific inventory/COGS postings and reconciliation have passing PostgreSQL evidence.

## 3. Test evidence required before promotion

Attach a machine-readable JSON result and test-run metadata containing:

- repository commit SHA, migration head and PostgreSQL version;
- test case ID, tenant/branch fixture IDs (non-production), expected and actual results;
- created source IDs (candidate/offer/employee/payroll run/payslip; requisition/PO/GRN/batch/sale);
- journal IDs and debit/credit totals where applicable;
- idempotency/concurrency outcomes and RLS denial evidence;
- test command, runner, timestamp, pass/fail and sanitized failure output.

Promotion is blocked by any failed test, skipped test, empty CI job, missing PostgreSQL run, unresolved migration head, tenant/branch leak, unbalanced journal, duplicate financial/stock posting or unverified statutory/provider claim.


## Stage 18 implementation update — leave entitlement ledger

The Stage 18 branch adds configurable, effective-dated leave policies and an append-only balance ledger. HR configures entitlement, carry-forward, maximum balance, negative-balance policy and proration; policies require independent approval. Accrual posting is idempotent and branch-aware, approved leave can be consumed against the configured balance, and reversals append compensating entries. Migration 0151 adds tenant RLS, FORCE RLS, branch-scope policy and uniqueness constraints.

This is a partial runtime fix only. The full payroll source-to-GL reconciliation, provider-confirmed statutory filing/payment callbacks, payslip delivery webhook/bounce verification, automated offboarding balance gate, and PostgreSQL/RLS/concurrency/browser acceptance still need implementation and evidence.
## Stage 18 follow-up controls

Paid leave approval now consumes the configured leave entitlement ledger; payroll snapshots include approved paid-leave evidence and opening/closing balances; offboarding blocks on non-zero ledger balances. Payroll source reconciliation now checks payslips, the posted accounting journal, bank-statement settlement evidence and statutory receipts. Resend delivery events are signature-verified and distinguish provider acceptance from actual delivery, bounce and complaint.

Provider/hardware acceptance remains explicitly blocked until KRA GavaConnect PAYE access and contract, NSSF employer integration contract, SHA employer integration contract, selected bank API sandbox/credentials and biometric device specifications/test hardware are supplied and verified. Manual statuses cannot impersonate provider receipts.