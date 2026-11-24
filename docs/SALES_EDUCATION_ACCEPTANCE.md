# Sales & Customer Operations and Education Management acceptance gate

**Status:** Source-level lifecycle alignment updated; end-to-end acceptance is NOT complete.
**Scope:** One integrated BOS solution category per domain, sharing identity, tenant/branch context, approvals, audit, billing, payments and the general ledger.

## Sales & Customer Operations

### Required lifecycle

Customer/contact → lead/opportunity → quotation draft → quotation issue and customer delivery → policy-based approval and customer acceptance → confirmed sales order → stock/fulfilment check → receivable invoice → provider/bank-verified payment → invoice allocation and receipt → AR, inventory and GL reconciliation.

### Source-level baseline and known gaps

- CRM contacts, leads, activities, quote lifecycle and quote-to-order conversion are documented.
- Quote-to-order conversion is idempotent and snapshots quote lines; source documentation says it does not reserve/deduct stock, create invoices, collect deposits, dispatch goods or notify customers.
- Billing/receivables and payment allocation exist as shared workflows, but a complete order-to-invoice-to-verified-payment orchestration is not evidenced by the source-level review.
- Quote delivery/signature/PDF, configurable discount approval, fulfilment/reservation integration, order-linked invoice creation, full frontend CRUD and end-to-end reconciliation require verification or implementation.
- Do not mark a payment successful from a user-entered reference. Require provider callback or bank evidence, then allocate against the correct invoice/order.
- Invoice-paid campaign attribution exists for linked invoices; validate duplicate invoice-paid event prevention and refund/credit-note attribution boundaries.

### Required invariants

1. Customer, quote, order, invoice, payment and allocation belong to the same organization; branch references must be authorized and mutually consistent.
2. An accepted, unexpired quote can create at most one order. Repeating the same conversion returns the original order; changed payload/key reuse is rejected.
3. The order snapshots commercial terms. Later quote edits cannot silently mutate an order or invoice.
4. Order quantity cannot exceed available/reservable stock under the selected fulfilment policy; concurrent reservations cannot oversell.
5. Invoice totals, tax, currency and due dates are server-calculated/validated. An order cannot be invoiced above its remaining uninvoiced value/quantity.
6. Payment callbacks are signature/correlation checked and idempotent. Unverified, pending, failed or ambiguous provider outcomes cannot settle an invoice.
7. Allocations cannot exceed the verified payment amount or invoice outstanding balance; split and partial allocations must preserve payment and invoice balances.
8. Posting creates balanced, immutable, source-linked journals in an open period. Refunds, credit notes and reversals are separately authorized and linked to the original transaction.
9. Quote/discount approvals enforce maker-checker where policy requires it; creators cannot approve their own restricted transaction. All state changes retain actor, timestamp, decision and reason.
10. API authorization and PostgreSQL RLS enforce tenant and branch scope independently of UI visibility.

### Minimum acceptance scenarios

- Create customer, issue quote, accept quote, convert to order, retrieve after reload.
- Reject expired/rejected quote conversion; repeat conversion and concurrent conversion produce one order only.
- Discount threshold: approval required; maker cannot self-approve; unauthorized approver is denied.
- Stock available, insufficient stock, concurrent reservation, partial fulfilment and cancelled order.
- Full and partial invoice; multiple invoices against one order; prevent over-invoicing and duplicate invoice.
- Verified full payment, partial payment, split allocation across invoices, duplicate callback, invalid signature, wrong amount/currency/reference, timeout/unknown and late callback.
- Duplicate allocation, over-allocation, refund, credit note and reversal.
- Confirm invoice balance = allocations outstanding; AR control = source subledger; journals balance; bank/provider settlement matches verified evidence.
- Tenant A cannot read, mutate, convert, invoice, allocate or export tenant B records. Branch A cannot access branch B records without an explicit authorized organization-wide role.
- Browser/API/database test proves the same persisted IDs and balances across customer → quote → order → invoice → payment.

## Education Management

### Required lifecycle

Application → admission review/decision → learner and guardian records → enrolment and class/stream placement → fee assessment and invoice → verified collection/payment allocation/receipt → attendance registers → examination timetable and seating → assessment/mark entry → moderation and approval → published results/report card/transcript → learner/guardian statement.

### Source-level baseline and known gaps

- School admissions, learner/class records, class placement history, attendance, assessments, examinations/timetables, marks, moderation, report-card approval, fee charges, fee receipts/allocations, statements and reconciliation endpoints are documented.
- The original school foundation explicitly lacked a full admissions review workflow, fee and finance integration, M-Pesa callback/refund integration, guardian-facing workflows and PostgreSQL concurrency/security acceptance.
- The advanced school API includes fee charges, idempotent receipts, independent bank/cash verification, guarded allocation, student statements, arrears, source-linked balanced journal posting and learner-level accounting reconciliation. Stage 21 hardening now rejects allocation before receipt verification and excludes pending receipts from collection totals. Provider-certified M-Pesa/card callbacks and refunds, complete bank reconciliation, PostgreSQL concurrency/security acceptance and school UAT remain outstanding.
- Admissions application/review, document evidence, class capacity/waitlists, guardian consent, safeguarding review, complete browser workflow and school pilot UAT remain unproven.
- Examination timetable/seating, assessments, mark entry, moderation and report-card states exist at source level; the full end-to-end exam-to-published-results workflow and permissions need acceptance evidence.
- JSON transcript export is documented; it is not a digitally signed PDF.

### Required invariants

1. Applicant, learner, guardian, enrolment, class, fee, attendance, examination and result records are tenant-owned and branch-scoped.
2. Admission numbers and learner identifiers are unique within the defined organization scope. Admission decision and enrolment are explicit, auditable state transitions.
3. A learner has one valid active placement for a given effective period; promotion/transfer preserves immutable history and cannot rewrite prior attendance or results.
4. Fee assessment is reproducible from approved fee schedules, academic year/term, class and applicable discounts/bursaries. Fee invoices and balances are not silently changed by later schedule edits.
5. Only verified payment evidence can create a settled receipt. Duplicate payment references/callbacks are idempotent; allocation is rejected until independent verification succeeds, and allocations cannot exceed receipt or learner outstanding balances. Pending receipts are excluded from collected-cash totals.
6. Bursary, waiver, discount, refund and write-off actions require appropriate independent approval and retain supporting evidence.
7. Attendance can be entered only for learners actively enrolled in the selected class on the attendance date; duplicates and cross-branch learner IDs are rejected.
8. Examination sessions validate date/time conflicts, class/subject/learner eligibility and seating uniqueness. Marks are bounded by maximum scores and cannot be edited after publication except through a controlled audited correction process.
9. Moderation and publication are permission-controlled; teachers cannot approve their own restricted results. Guardian access is limited to explicitly linked learners and granted data categories.
10. Fee subledger, receivables, cash/bank, refunds and GL control accounts reconcile. All journals are balanced, immutable and source-linked.

### Minimum acceptance scenarios

- Application create, document evidence, approve/reject, admission number assignment and duplicate application protection.
- Enrol learner, assign guardian, class/stream, branch; transfer/promote and verify full placement history.
- Fee schedule assessment, invoice/charge, bursary/waiver approval, fee adjustment and learner statement.
- Pending receipt cannot allocate or post; verified full/partial fee payment, duplicate receipt, split allocation, over-allocation, wrong learner, wrong tenant, refund and reversal.
- Fee-to-AR/GL journal and bank-statement reconciliation, including unmatched and duplicate bank lines.
- Attendance present/absent/late/excused, correction, duplicate batch row, inactive learner, wrong class and concurrent register submissions.
- Exam timetable create/publish, overlapping sessions, seating duplicate, absent/ineligible learner, mark boundary, moderation, approval and publication lock.
- Guardian can see only linked learner information; teacher, registrar, bursar and examination officer permissions are independently tested.
- Tenant A and branch A cannot read or mutate tenant B/branch B learner, fee, attendance, marks, transcript or guardian data.
- Browser/API/database test proves the same learner, fee balance, receipt, attendance register and published result survive reload and are consistent in reports.

## Test and release requirements

Run against a disposable PostgreSQL database using the actual non-owner runtime role and forced RLS—not SQLite alone or a table owner/superuser.

- Clean Alembic upgrade to one head; downgrade/re-upgrade where supported.
- Two independent tenants and at least two branches per tenant.
- Concurrent conversion, stock reservation, invoice creation, payment callback/allocation, fee receipt/allocation, attendance upsert and exam publication.
- Idempotency/replay tests with same key/same payload and same key/changed payload.
- Maker-checker, least-privilege role matrix, audit completeness and branch denial.
- API integration tests plus browser tests using real API calls and database persistence.
- Verify balanced journals, subledger/GL parity, provider/bank evidence and reload persistence.
- Save machine-readable test output, database assertions, browser artifacts and failure evidence.

**Release decision:** Keep both categories in progress until the above evidence passes in CI and staging, with named business UAT sign-off. Do not run migrations or acceptance tests against the production database, do not enable live payment transactions for testing, and do not promote to production based on route presence or documentation alone.

## Implementation increment — sales, school ledger, enrolment and exams

The implementation branch adds:
- Full-value invoice generation from confirmed CRM sales orders, preserving order/customer/branch/currency links and invoice line snapshots.
- Imported bank-statement evidence requirement for customer invoice payment posting.
- School initial enrolment for admitted learners with class/branch validation and an audited enrolment event included in placement history.
- School fee receipt verification by imported bank evidence or independent cash count; GL posting is blocked until verified, fully allocated and all related fee charges are posted.
- Independent moderation of assessment marks and a requirement that all marks be covered by an approved moderation decision before publication.
- Workspace actions for order invoicing, student enrolment, fee receipt verification/posting and exam workflow.

**Evidence boundary:** These are source changes and contract tests. CI, disposable-PostgreSQL concurrency/RLS, browser-to-database acceptance and provider sandbox tests must still pass. M-Pesa/card callback-to-invoice/school-fee integration is not certified by this increment. No production database or live provider was used.


## Stage 21 implementation update — 24 November 2026

The Stage 21 branch hardens the school payment and academic publication controls:
verified-first allocation; separate pending receipt reporting; report-card author/
submitter separation from approval; and a separate publisher from the approver.
Regression tests cover pending-receipt allocation rejection and the collection
reporting contract. These are code-level changes only until the branch CI and
staging acceptance evidence are green.

Do not mark Education Management accepted until the complete learner lifecycle
and finance reconciliation scenarios above pass on disposable PostgreSQL with
two tenants and multiple branches, the browser workflows pass, and school
registrar/teacher/bursar/guardian UAT and safeguarding review are signed off.


## Stage 21 completion implementation — 24 November 2026

Additional API workflows now include:
- Admissions application submission, private malware-cleared evidence references, independent review decisions, capacity-aware waitlisting, waitlist ordering and explicit enrolment into the existing learner/class records.
- Bursary/scholarship/waiver requests and independent approval, fee adjustments with independent approval, and refund request/approval with separate settlement verification.
- Provider-confirmed Daraja STK school fee collections: initiation is persisted before the provider call; only a callback matching token, checkout request, amount, phone and unique receipt marks the receipt verified. Provider success is not inferred from the STK initiation response.
- Daraja B2C refund initiation and callback correlation; successful payouts remain pending ledger posting until a separate finance actor posts the refund reversal.
- Bank statement debit/credit matching to the exact school receipt/refund journal line, and school reconciliation across charge journals, receipt journals, fee allocations, bursary/adjustment movements, refunds, student balances and bank evidence.
- Published report-card PDF and PDF transcript endpoints with private/no-store response headers and a SHA-256 transcript digest.
- Guardian SMS/WhatsApp fan-out through the existing encrypted retrying delivery outbox; provider delivery receipts are queryable by school notification ID. No delivery is marked delivered until the provider receipt callback arrives.

Admission supporting evidence is linked to existing organization-owned ManagedFile objects only when the object is private, malware-cleared, within size/type limits and not deleted. This API does not accept arbitrary public URLs or client-supplied object keys.

**Acceptance still required before production:** run CI on the completion PR; execute PostgreSQL two-tenant/two-branch negative tests and concurrent replay tests; exercise the Safaricom Daraja sandbox with actual callbacks and duplicate/replay/timeout cases; validate bank statement sign/account/reference/date behavior; verify private storage download authorization; test SMS/WhatsApp provider delivery receipts; and complete signed registrar, teacher, bursar and guardian UAT plus safeguarding review. Browser workflows must use the deployed staging API and disposable staging data. No production database or live payment collection is authorized by this change.


## Stage 21 source implementation update — 24 November 2026

The current completion branch adds private scanned admission and financial evidence,
independent admission-document and safeguarding reviews, admission decisions,
capacity-locked enrolment, waitlist ordering, maker/checker bursaries and fee
adjustments, evidence-backed refunds, Daraja STK/B2C callbacks, M-Pesa settlement
statement matching, school bank-line matching, statement closure reporting, PDF
report cards/transcripts, and guardian provider-delivery receipts.

A school M-Pesa fee receipt is not eligible for accounting posting solely because
an STK callback succeeded: its exact receipt and amount must also match an imported
Safaricom settlement statement line. Bank/card receipts must match the exact
statement line and their posted journal line; the bank statement itself remains
open until all statement lines are matched and the shared accounting reconciliation
confirms opening and closing balances.

### Release evidence still required

- Backend pytest, Alembic clean upgrade/downgrade/re-upgrade and school tests green.
- Disposable PostgreSQL tenant A/B and branch A/B denial tests under the
  NOBYPASSRLS runtime role, plus the school class-capacity concurrency test.
- Browser-to-database scenarios for registrar admission/evidence/safeguarding/
  enrolment, teacher attendance/marks/report-card approval, bursar fee/bursary/
  refund/reconciliation, and guardian linked-learner portal/PDF/notification views.
- Daraja sandbox STK and B2C callbacks, Safaricom settlement imports, and SMS/
  WhatsApp provider delivery receipts verified end-to-end.
- School registrar, teacher, bursar and guardian UAT sign-off, including safeguarding
  review and branch/tenant access tests.

These release checks are not replaced by source-contract tests or the generic
frontend API smoke test. Current GitHub Actions attempts are failing before runner
allocation (runner ID 0 and no executed steps), so no test pass is claimed. Vercel
deployment remains blocked by its provider's daily deployment rate limit. The
completion PR must remain unmerged until CI, disposable PostgreSQL and school UAT
evidence are available. No production database or live payment transaction is
part of this implementation.
