# Priority 4 — Integrated business-system gap remediation register

**Sequence:** Finance → Workforce → Inventory → Sales → Education → Healthcare → Hospitality & Property → Financial Institutions.

**Status:** Audit and remediation in progress. No category in this register is accepted until its required PostgreSQL, API, UI, security and reconciliation evidence has been executed and reviewed.

## Rules for this register

- A route, schema, UI form, or unit test is evidence of a source foundation only; it is not proof of a complete business lifecycle.
- Fix categories in the agreed sequence. Do not begin implementation of the next category until the current category passes its acceptance gate, unless the product owner explicitly records an exception.
- All destructive, concurrency, migration, callback and recovery tests use disposable PostgreSQL and provider sandboxes. Never use production as a test fixture.
- For each business operation, prove same-key/same-payload replay, same-key/changed-payload conflict, concurrent duplicate safety, atomic rollback, tenant/branch denial, audit, and source-to-subledger-to-GL reconciliation.
- Provider references, generated schedules, and locally stored status values are not proof of external settlement or statutory filing.

## 1. Finance — current gate

**Source status:** Journal creation now has a tenant-scoped idempotency key, canonical request fingerprint, PostgreSQL uniqueness guard, replay response, changed-payload conflict, and an authored PostgreSQL acceptance test. A source-level defect in generic integrity-error handling was corrected in commit `cea15ddad0cc750e6d39c743e1547061c79f5ac5`.

**Confirmed remaining gaps / evidence not yet available:**
- The Finance PostgreSQL acceptance test has not been executed. Migration 0148 has not been applied to staging.
- The new journal idempotency key remains optional for compatibility; requests without a key do not have the exact-once guarantee.
- Full Finance acceptance still needs source-document-to-journal linkage and reconciliation across invoices, receipts, payments, bank matches, FX, budgets, fixed assets, payroll, POS and refunds.
- Journal approval/posting, reversal, bank-statement matching and all source allocations need retry/concurrency/rollback proof, not only journal-creation proof.
- Tenant/branch negative API tests and direct PostgreSQL RLS tests must run under the staging runtime role.
- Trial balance, subledger, bank and provider totals must reconcile with explicit currency, effective date and FX evidence.

**Gate:** PostgreSQL happy path, sequential and concurrent replay, changed-payload conflict, forced rollback, maker-checker, tenant/branch denial, reversal and source-to-GL reconciliation. Then review migration 0148 and the complete Finance lifecycle evidence.

## 2. Workforce

**Source foundations:** Recruitment, offer acceptance, employee onboarding, attendance, leave, effective-dated payroll rules, payroll runs, payslips, payment batches and statutory schedules are present in the repository.

**Gaps to close and prove:**
- Execute the complete candidate → accepted offer → hire → onboarding → independent activation → attendance/leave → payroll → payslip → payment settlement → statutory remittance → accounting lifecycle.
- Prove exactly-once behaviour under retries and concurrency for hire, attendance events, payroll runs, payslip generation, payment batches, settlement confirmations and statutory remittances.
- Prove every payroll input is approved and frozen into an immutable run snapshot; changes to rules or employee data must not silently mutate a completed run.
- Verify Kenya PAYE, NSSF, SHIF and Housing Levy rules against current official effective-dated sources and obtain HR/Finance approval. Code-level validation is not statutory certification.
- A payment reference or generated remittance schedule is not proof of salary transfer or authority filing; obtain provider/authority acknowledgement evidence.
- Execute PDF content, employee-only access, tenant/branch denial, download/print and physical-printer tests.
- Reconcile gross pay, employer costs, net pay, statutory liabilities, settlement and reversals to balanced journals.

**Gate:** Disposable PostgreSQL concurrency and rollback tests, two-tenant/multi-branch isolation, immutable payslip and payroll snapshots, verified settlement/remittance evidence, and HR/Finance UAT.

## 3. Inventory

**Source foundations:** Procurement, inspected goods receipts, batches/lots/serials, transfers, reservations, stocktakes, FIFO/weighted-average valuation and landed-cost allocation are present.

**Confirmed implementation gap:** The existing POS source journal builder records tenders, discounts, gross revenue and output tax, but does not add batch-cost-derived COGS and inventory-relief lines. Inventory valuation reporting alone does not post to the general ledger.

**Gaps to close and prove:**
- Add immutable sale-line-to-batch cost allocations and idempotent balanced COGS/inventory-relief journals; returns must create linked compensating entries.
- Define and implement accounting posting contracts for stocktake adjustments, write-offs, transfers and expiry/quarantine movements.
- Prove stock movement, batch decrement, reservation consumption and corresponding journal effects commit or roll back atomically.
- Test simultaneous GRN inspection, issue, reservation, transfer receipt, return and landed-cost capitalization; no negative stock or double allocation.
- Reconcile movement ledger to batch quantity and warehouse balances, and reconcile remaining FIFO/weighted-average layer cost to inventory GL.
- Complete two-tenant/multi-branch negative tests and guided operational forms.

**Gate:** PostgreSQL concurrency, stock ledger/batch/warehouse reconciliation, sale/return COGS posting, transfer and adjustment accounting, RLS and branch tests.

## 4. Sales

**Source foundations:** CRM quotes/orders, POS checkout, shifts, tenders, returns/refunds, payment adapters and accounting integration are present.

**Gaps to close and prove:**
- Prove quote/order conversion, reservation, checkout, invoice/tax, payment confirmation, stock issue, receipt, shift close, settlement, return and refund as one connected lifecycle.
- Make sale conversion, invoice creation, payment allocation, provider callback, stock issue, loyalty adjustment, refund and journal links exactly-once under sequential and concurrent replay.
- Test final-unit checkout races, split tenders, partial payments, partial returns, refund ceilings, chargebacks, timeout/unknown provider outcomes and callback replay.
- Keep external payments pending until provider-confirmed evidence; reconcile provider settlement files/statements to payment allocations and GL.
- Link every sold line to its inventory cost allocation and COGS/inventory journal; reverse these effects once on valid returns.
- Prove POS cash controls, device-bound receipt printing, offline/timeout recovery and maker-checker for voids, discounts and refunds.

**Gate:** Browser-to-API-to-PostgreSQL-to-provider-sandbox E2E, stock and finance reconciliation, concurrency and callback replay, and physical device UAT.

## 5. Education

**Source foundations:** Student, class, attendance, assessment, marks, grade-band, enrollment-history, timetable and fee-related route families exist.

**Gaps to close and prove:**
- Connect application/admission, identity resolution, enrolment, placement, class/subject assignment, attendance, assessment, results approval/publication, fee assessment, receipt allocation and learner statements.
- Prove admission/enrolment/placement/fee generation and payment callback idempotency; duplicate requests must not create duplicate learners, history entries, charges, receipts or journals.
- Enforce registrar, teacher, bursar, parent/guardian and learner permissions at object and branch/campus level; test cross-campus and cross-tenant denial.
- Reconcile fee schedules, invoices, bursary/discounts, receipts, arrears, refunds and GL with independent approvals and immutable source links.
- Verify academic-year rollover, learner transfers/withdrawals, corrections and result publication audit.

**Gate:** PostgreSQL lifecycle replay/rollback, role-by-role and campus isolation, fee-to-ledger reconciliation, and registrar/teacher/bursar UAT.

## 6. Healthcare

**Source foundations:** Hospital admissions, wards/beds, patient movement, clinical workflows, privacy controls, pharmacy, laboratory, dispensing and healthcare billing route families exist.

**Gaps to close and prove:**
- Connect patient registration, appointment/triage, encounter/admission, orders, sample custody, result validation/release, prescription validation, dispensing, billing, insurance/payment, discharge and clinical closure.
- Enforce minimum-necessary clinical access, patient relationship, department and branch rules; audit break-glass access and denied access without exposing protected data.
- Prove concurrent bed allocation/transfer cannot double-assign capacity; ensure clinical orders, lab releases and dispensing are idempotent and version-bound.
- Ensure dispensing decrements the exact valid batch/expiry and records stock/valuation/COGS effects once.
- Bill only valid billable events; reconcile payer/patient allocations, invoices, receipts, refunds and GL.
- Test independent clinical result release and pharmacist authorization, including reversal/correction history.
- Use synthetic patient records only in acceptance tests.

**Gate:** Synthetic-patient E2E, clinical/privacy permission tests, PostgreSQL concurrency, pharmacy batch/stock reconciliation, billing-to-GL reconciliation and clinical UAT.

## 7. Hospitality & Property

**Source foundations:** Shared industry registers and specialist hotel/property routes cover properties, units, tenants, leases, rent, maintenance, inspections, rooms, guests, reservations, housekeeping and folios.

**Gaps to close and prove:**
- Complete hotel guest → availability → reservation/deposit → room allocation → check-in → folio/service charges → checkout → invoice/payment/refund/settlement.
- Complete property unit → tenant → approved lease → rent schedule → invoice → receipt/deposit → arrears/adjustment → lease close/refund.
- Enforce database-level capacity and concurrency guards against double-booking rooms/units; test overlapping dates, cancellation and rebooking.
- Connect housekeeping/maintenance readiness to room allocation and occupancy; prevent check-in to unavailable rooms.
- Reconcile taxes, service charges, deposits/liabilities, rent, refunds and payments to accounting; distinguish refundable deposits from revenue.
- Prove idempotent rent generation, folio charges, check-in/out, payment callbacks and settlement; test split folios and late checkout.
- Ensure property/guest/tenant privacy and branch access are correctly scoped.

**Gate:** Concurrent reservation tests, full hotel and property PostgreSQL lifecycles, deposit/tax/GL reconciliation, isolation and operator UAT.

## 8. Financial Institutions

**Source status:** The repository's SACCO/Microfinance/Chama module explicitly describes itself as partial. Implemented foundations include member registration/KYC, protected KYC review, savings/share subledgers and approved withdrawals.

**Explicit remaining scope from the module status:**
- Savings product configuration, withdrawal limits/notice periods, share redemption and member exit.
- General-ledger journals, cash/bank reconciliation, correction and reversal workflows.
- Groups/chama, loan products and applications, affordability assessment, guarantors/collateral, multi-level approvals and disbursement.
- Interest/penalty schedules, repayments, arrears, restructuring, dividends and member statements.
- Member portals, meetings/voting, portfolio risk analytics, M-Pesa/bank adapters, monitoring, backup/restore and end-to-end UAT.

**Gaps to close and prove:**
- Complete member/KYC → savings/deposit/withdrawal/share → loan origination/assessment/approval/disbursement → schedule → repayment/penalty/reversal → arrears/restructure → GL/reconciliation.
- Prove immutable member ledger and loan allocations, balance locking, exactly-once disbursement/repayment and compensating reversals.
- Enforce credit maker-checker, guarantor consent, collateral verification, affordability and insufficient-funds controls.
- Reconcile savings liabilities, loan principal, accrued interest, penalties, fees, cash/bank/provider settlement and GL.
- Verify provider callbacks and bank/M-Pesa statements in sandbox; a supplied reference is not settlement proof.
- Add audited statements and portfolio/risk reporting with stable pagination and scoped exports.

**Gate:** Complete SACCO/Microfinance lifecycle, PostgreSQL concurrent ledger tests, maker-checker and RLS, provider sandbox, statements and GL reconciliation, backup/restore and member/staff UAT.

## Cross-system completion criteria

Every category must demonstrate:
1. Stable idempotency scope and canonical request fingerprint; same-key/same-payload replay returns the original resource/result; changed semantic payload returns conflict.
2. Database uniqueness and row locking under concurrent PostgreSQL requests.
3. Source state, dependent records, journal/subledger effects and audit event commit atomically.
4. Durable outbox/retry for external providers and notifications; worker restart cannot duplicate business effects.
5. Tenant and branch isolation through authenticated APIs and direct SQL under the staging runtime role.
6. Maker-checker and object-level permissions enforced server-side.
7. Immutable source references, reversals as compensating entries, and complete audit correlation.
8. Explicit currency, FX rate/source/time/rounding, and no silent aggregation across currencies.
9. Stable cursor pagination and permission-checked, audited exports.
10. Machine-readable acceptance evidence tied to commit SHA, migration head, PostgreSQL version, synthetic tenant fixtures and test runner.

## Current execution boundary

Finance remains the active category. The latest Finance source correction is committed on `priority-4-integrated-lifecycles`, but PostgreSQL acceptance has not run. No category is marked passed. Workforce is next only after Finance passes; the remaining categories follow the fixed sequence above. No production migration, production database write, provider activation or deployment is authorized by this register.
