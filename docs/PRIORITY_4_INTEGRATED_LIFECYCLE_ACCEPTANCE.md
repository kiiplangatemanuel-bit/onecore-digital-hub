# Priority 4 — Integrated Business System Lifecycle Acceptance

Status: **acceptance specification; Finance implementation is in progress, and category acceptance is not yet complete**.

This gate covers the eight integrated solution groups in the OneCore BOS. A solution category is one connected business system; internal capabilities must share authoritative records, permissions, branch context, audit history and financial effects.

## Release invariant: one accepted business event, one set of effects

For every lifecycle command, the API must provide all of the following:

1. A caller-supplied idempotency key scoped at least by organisation and operation/resource family. Branch identity is included in the request fingerprint and validated against the active membership.
2. A canonical request fingerprint. Reuse of the same key with the same semantic request replays the original result; reuse with different payload, branch, currency, source or target returns HTTP 409.
3. A database uniqueness constraint as the final concurrency guard. A pre-insert lookup alone is not sufficient.
4. The source state transition, dependent ledger/stock/finance rows, idempotency result, and audit event commit in one PostgreSQL transaction. A failed transaction leaves none of those effects committed.
5. External provider calls and notifications use a transactional outbox or durable delivery record. A worker retry must not repeat a financial or operational effect.
6. Immutable source references and compensating entries for reversals. Posted journals, stock ledger entries, receipts and payment evidence are not silently rewritten.
7. Tenant and branch scope enforced in the API and by PostgreSQL RLS. Cross-tenant and cross-branch attempts must not disclose the existence of protected records.
8. Currency is explicit on every monetary source and dependent posting. Cross-currency effects require a stored rate, rate source, effective timestamp, rounding policy and base/transaction currency amounts. No implicit conversion.
9. Audit events identify actor, organisation, branch, source resource, operation, idempotency key (or a non-sensitive hash), outcome and correlation ID. Secrets and sensitive personal/clinical data are excluded.
10. A replay response identifies that it is a replay without creating another dependent record.

A passing test must query PostgreSQL after each action and after a replay/concurrent replay. It must compare counts and amounts of dependent records, not merely HTTP status codes.

## Integrated lifecycle matrix

| Integrated system | Primary lifecycle | Required dependent effects | Exact-once proof |
|---|---|---|---|
| Finance | Source document/transaction → validation → maker-checker approval → post → statement/report | One immutable journal header and balanced lines; one source-to-ledger link; audit event; updated statement/trial-balance projection | Retry and concurrent post produce the same journal ID; changed payload conflicts; failed posting leaves no journal/link; reversal creates one compensating journal |
| Workforce | Employee onboarding/change → attendance/leave → approved payroll calculation → payslips → payment batch → statutory remittance → accounting | One payroll run per idempotency scope; one payslip per employee/run; one accrual journal/link; one payment batch item per employee; one remittance batch/ledger effect | Repeat calculation/approval/pay/remittance and concurrent calls; verify no duplicate payslips, journals, payment items or liabilities; reject cross-branch employee |
| Inventory | Purchase order → receipt/inspection → stock receipt → reservation/issue/transfer/stocktake → valuation/COGS | One movement per source line; correct warehouse/branch balances; reservation allocation; valuation layer; linked AP/COGS journal where configured | Replay receipt/dispatch/receive/issue and race two stock operations; verify movement count, on-hand and reserved balances, and journal links |
| Sales | Quote/order → fulfilment/checkout → payment confirmation → invoice/tax → stock issue → return/refund → settlement | One sale/order conversion; one invoice; one payment allocation per provider reference; one stock issue per sale line; one journal; one receipt; return/refund and loyalty adjustments | Replay checkout and provider callback; concurrent duplicate submissions; replay returns/refunds; verify payment, stock, tax, receivable, revenue, COGS and loyalty effects each occur once |
| Education | Application/admission → learner enrolment/placement → attendance/assessment → fee charge → receipt verification → fee ledger/GL | One learner/admission identity; one placement event per transition; one fee charge per source; one receipt allocation; one balanced fee journal after independent receipt verification | Replay admission, enrolment, placement, fee generation and receipt callback; verify one learner/history row/charge/allocation/journal; reject unverified receipts |
| Healthcare | Patient registration → encounter/admission → orders/results/dispensing → invoice/insurance → verified payment → GL | One patient identity within tenant; one encounter/order/dispense per source; batch/stock movements; one invoice/payment posting link; one journal; access/audit records | Replay registration, dispense, billing and payment callbacks; verify stock, invoice, insurance and GL effects once; enforce patient/branch grants and privacy boundaries |
| Hospitality & Property | Booking/reservation → room/unit allocation or lease → check-in/occupancy or rent schedule → folio/invoice → payment/deposit → checkout/settlement | One active room/unit allocation; one folio/rent charge per source period; one payment allocation; one journal; correct room/unit/lease state; housekeeping/maintenance task | Replay confirmation/check-in/checkout/rent generation/payment; race two reservations for one room/unit; verify no double booking, duplicate rent or folio charges, duplicate journal or payment |
| Financial Institutions | Member onboarding/KYC → savings/share deposit or withdrawal → loan application/approval/disbursement → repayment/arrears → GL/reconciliation | One member identity; one immutable savings/share ledger entry; one loan/disbursement schedule; one repayment allocation; one balanced journal/source link; KYC access audit | Replay member onboarding, transaction, disbursement and repayment; concurrent same-key posting; verify balances and ledger entries once; reject insufficient funds, invalid maker/checker and cross-tenant access |

## Required PostgreSQL acceptance scenarios

### A. Common transaction/idempotency harness
- Execute identical requests sequentially and concurrently using the same key and payload.
- Execute same key with changed amount, currency, branch, source ID, line quantity or destination; expect 409 and no additional writes.
- Force an exception after source-row mutation but before dependent writes; verify full rollback.
- Force an exception after dependent rows are staged but before commit; verify full rollback.
- Simulate worker termination after claim and before acknowledgement; retry must complete or report the already-completed effect without duplication.
- Verify unique constraints, foreign keys, check constraints and transaction isolation under PostgreSQL (not SQLite only).

### B. Isolation and authorisation
- Run authenticated API tests with two organisations and at least two branches per organisation.
- Test read, create, update, approve, post, export and replay routes with missing, wrong-tenant and wrong-branch IDs.
- Execute direct SQL as the application runtime role with tenant/branch context to prove RLS denies cross-tenant and cross-branch reads and writes.
- Confirm unrestricted organisation-level access is intentional and does not accidentally widen branch-scoped membership.

### C. Reconciliation and reporting
- Each source adapter emits a stable source type, source ID, organisation, branch, transaction currency, amount, effective date, status, idempotency key and immutable source reference.
- Reconciliation run is idempotent for (organisation, branch scope, source family, period, currency, run key).
- Totals reconcile from source records to subledger to posted GL, with explicit treatment of pending, reversed, voided and unverified records.
- Pagination uses stable ordering and a cursor; filters cannot cross tenant/branch scope.
- Export is permission checked, scoped, audited, bounded, and generated from the same filtered dataset as the API response. Repeated export requests must not create duplicate financial effects.
- Currency conversion differences and rounding are visible and traceable; reports never silently aggregate unlike currencies.

## Test execution and evidence rules

- Unit and SQLite tests are useful for fast logic checks but are not PostgreSQL acceptance evidence.
- PostgreSQL integration tests must run against a disposable isolated staging database migrated from the current repository Alembic head. Never point these tests at production.
- Every lifecycle test records the commit SHA, migration head, database identity (redacted), test name, request correlation IDs and before/after row counts.
- A category is accepted only when its primary happy path, retry/replay, concurrent duplicate, rollback, tenant/branch denial and reconciliation assertions all pass.
- A source review, a test authored, a test skipped, or a CI job that fails before its steps start is not a passing test.
- Do not promote Priority 4 code or run production migrations until the staging evidence is reviewed and separately approved.

## Current evidence boundary

Existing repository coverage includes domain-specific tests for accounting, payroll, inventory transfers/reservations, POS contracts, healthcare accounting, school schemas and industry resource transitions. Some flows already have idempotency helpers or source-to-ledger links. This document does **not** assert that the matrix above has been implemented or accepted end to end. The first Finance slice now adds tenant-scoped idempotency for journal creation and a PostgreSQL acceptance test for sequential replay, conflicting payloads and concurrent duplicate submissions; that test has not yet been executed. Journal approval, reversal replay, source-to-ledger reconciliation and the full Finance lifecycle still require further implementation and executed staging evidence. In particular, static/schema tests, SQLite tests and isolated helper tests do not prove PostgreSQL concurrency, RLS behaviour, external provider confirmation, or complete cross-system lifecycle integrity.
