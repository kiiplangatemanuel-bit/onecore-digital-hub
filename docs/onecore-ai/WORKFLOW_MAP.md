# Module workflow map

This is the initial cross-domain workflow index. It is intentionally explicit about shared stages and must be enriched from each route, schema, model, migration and test. A workflow is not considered accepted merely because its module route exists.

## Standard workflow contract
For each operation, record:
- **Actor and scope:** user role, active organisation, branch, API credential scope if applicable.
- **Inputs:** required identifiers, quantities, amounts, currency, dates, idempotency key, evidence and validation rules.
- **State machine:** allowed current state, transition, terminal states and retry rules.
- **Approval:** maker/checker separation, quorum/tier, delegation, expiry and revocation behavior.
- **Outputs:** persisted record IDs, status, receipt/document, events and user-visible result.
- **Permissions:** exact backend permission/dependency and RLS policy; UI visibility is not authorization.
- **Accounting:** source event, journal lines, tax, control account, posting date, reversal and reconciliation.
- **Dependencies:** upstream records, entitlements, provider configuration and downstream consumers.
- **Failure/recovery:** duplicate request, partial failure, timeout, provider uncertainty, reversal and audit.
- **Evidence:** source files, migration revisions, tests and staging/production acceptance.

## Cross-module lifecycle maps
| Domain | Inputs and workflow | Outputs / downstream | Approval and accounting |
|---|---|---|---|
| Identity / organization | Invite, verify, MFA, accept membership, assign role/branch, suspend/revoke | Session, membership, scoped workspace, audit | Privileged actions require MFA/role controls; no GL posting |
| Sales & Customer Operations | Customer/contact → qualify → quotation → independent approval where policy requires → customer acceptance → confirmed sales order → fulfilment/stock check → receivable invoice → verified payment → allocation/receipt → reconciliation | Customer, quote, order, invoice, payment allocation, receipt, stock movement and campaign attribution | Quote/discount approval and branch scope; invoice posting through shared AR; payment success only from verified provider/bank evidence; source-to-GL and bank reconciliation required |
| Billing / receivables | Customer + lines + tax + due date → draft → approve/post → payment allocation → receipt | Invoice, balance, receipt, aging | Posting requires permission/period checks; AR, revenue, tax lines from configured rules |
| Subscriptions | Plan + organization + term → request/payment review → activate/suspend/renew/cancel | Entitlements and service access | Platform approval/payment verification; subscription revenue policy must be verified |
| Payments | Payment intent/reference → provider request/callback → verify → allocate → reconcile/refund | Provider transaction, allocation, settlement, audit | Never infer success from submitted reference; GL cash/clearing/fees require verified provider event |
| Finance | Account + journal lines + period → draft → validate → approve/post → statements/reconciliation | Posted journal, trial balance, statements | Maker/checker, balanced debits/credits, open period; reversal is a new linked journal |
| HR / payroll | Employee + attendance/earnings/deductions → calculate → review → approve run → payslips → payment batch → remittance | Payroll register, payslips, batch, statutory schedule | Payroll approval and restricted HR permissions; payroll expense/liability journals require approved run |
| Inventory | SKU + warehouse + quantity + source → receive/issue/transfer/reserve/stocktake → reconcile | Stock ledger, available quantity, valuation | Approval for stocktake/adjustment; inventory and COGS journals only from verified posting rules |
| Procurement | Requisition → review → RFQ → compare/award → PO approvals → inspected receipt → invoice match → supplier settlement | PO, receipt, AP invoice, supplier payment | Tiered approvals, three-way match; inventory/expense and AP effects |
| POS | Cashier shift → server-priced checkout → tender/provider verify → receipt → return/refund → close/count/review | Sale, stock issue, tender, shift reconciliation | Cashier scope, independent shift review; sales/tax/COGS/cash-clearing effects |
| Education Management | Application → admission review/decision → student and guardian → enrolment/class placement → fee assessment/invoice → verified collection/allocation/receipt → attendance → examination timetable/seating → assessment/mark entry → moderation/approval → published results/report card/transcript | Applicant, learner, guardian, enrolment history, class roster, fee ledger, receipt, attendance register, examination session, marks and published results | Registrar/teacher/bursar separation; tenant/branch and guardian relationship scope; fee-to-AR/GL and bank reconciliation; result publication approval and immutable published marks |
| Hospital | Patient registration → appointment/triage → encounter/order/admission → clinical close/discharge | Clinical record, orders, billable events | Clinical access grants and break-glass audit; billing through approved billing workflow |
| Pharmacy | Prescription → pharmacist validation → dispense → batch/expiry decrement → payment/billing | Dispense record, stock ledger, traceability | Licensed role and prescription checks; inventory/COGS and billing effects |
| Laboratory | Order → sample collection/accession → custody → test/result → validation/release | Result/report, patient record, audit | Authorized validation/release; billing event per configured policy |
| SACCO | Member/KYC → savings → credit application/assessment → approval → disbursement → schedule → repayment/penalty/reversal | Member ledger, loan balance, receipts, arrears | Credit maker/checker; loan receivable, savings liability, interest and penalty accounts |
| Property | Property/unit → tenant/lease → rent invoice → receipt/deposit → arrears/maintenance | Lease, rent ledger, deposit liability, arrears | Lease/discount/deposit approval; rent AR/revenue and deposit liability |
| Hotel | Reservation → room assignment → check-in → folio/charges → checkout/payment | Occupancy, folio, housekeeping, receipt | Rate/discount/void approvals; guest AR/revenue/tax/cash |
| Restaurant | Menu/recipe → table/order → kitchen ticket → POS payment → stock/waste/shift close | Order, ticket, sale, stock movements | Void/discount/waste controls; sales/tax/COGS/cash |
| Services | Job request → quotation/approval → assignment → work completion → invoice → payment | Job card, labour/material use, invoice, receipt | Job completion acceptance; WIP/expense, revenue and AR rules |
| Developer / webhooks | Scoped key → register HTTPS endpoint → sign event → delivery/retry → rotate/revoke | Key metadata, signed event, delivery receipt | Org admin and least-privilege scopes; no accounting unless business event |
| Support / knowledge | Ticket/article → classify → assign → resolve → verify → publish sanitized resolution | Resolution record, approved KB article, audit | Only designated reviewers publish global material; no automatic conversation ingestion |

## Required module dossier template
Create one dossier per module in `modules/<module-id>.md` with:
1. Purpose and roles.
2. Source routes and frontend screens.
3. API endpoints (method, path, request schema, response schema).
4. Database tables, constraints, RLS and migrations.
5. State machine and transition rules.
6. Permission keys and branch/tenant scope.
7. Approvals, maker/checker and delegation.
8. Accounting entries and reconciliation controls.
9. Events, notifications and external integrations.
10. Dependencies and failure recovery.
11. Test evidence and deployment status.

## Evidence discipline
The initial table is a discovery map, not a detailed implementation claim. Exact endpoint paths, permission keys, table names and journal accounts must be extracted from current source and tests. If they cannot be found, record `unknown` and open a documentation gap rather than inventing a contract.
