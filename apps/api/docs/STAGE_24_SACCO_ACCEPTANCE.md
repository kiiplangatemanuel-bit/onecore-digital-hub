# Stage 24 — SACCO and financial institution acceptance

Status: **OPEN — not accepted for staging or production**

This document is the release contract for the SACCO solution. Existing member savings/share ledger and loan-origination foundations are partial capabilities; they do not satisfy the complete scope below. No requirement is accepted based on a UI-only or staff-entered reference.

## Required implementation and evidence

| Workstream | Required behaviour | Minimum acceptance evidence |
|---|---|---|
| Savings products | Tenant-owned product versioning; currency; eligibility; minimum/maximum opening and balance; deposit/withdrawal limits; notice period; fees; interest method/rate/day-count/compounding; effective dates; independent approval of product changes | API/schema tests for invalid terms, effective-date boundaries, fee/interest rounding, concurrent limit enforcement and branch scope |
| Shares and member exit | Share redemption with lock/recheck; exit eligibility and settlement calculation; maker-checker; exit blocks new activity; outstanding loans/guarantees settled or explicitly transferred; immutable compensating reversals | Double-redemption race test, reversal-chain audit, exited-member access tests, GL and cash settlement reconciliation |
| Savings/share accounting | Balanced journals linked idempotently to source transactions; configured control accounts; cashbook; bank statement import/matching; unmatched/duplicate/amount mismatch exception handling | Source-to-GL reconciliation, journal balance assertions, duplicate callback/import tests, PostgreSQL transaction tests |
| Dividends | Board declaration and period eligibility; distributable pool and policy; per-member allocation; rounding residual handling; independent approval; payment batches and reversals | Reproducible allocation tests, quorum/segregation tests, provider settlement reconciliation and member statement evidence |
| Loan servicing | Contractual interest accrual and penalty policy; due/overdue ageing; arrears/collections; restructuring schedules with approval; write-off and recovery accounting | Day-count and rounding tests, no double-accrual/idempotency tests, schedule invariants, balanced journals, arrears ageing and recovery reconciliation |
| Consolidated statements | Savings, shares, fees, interest, dividends, redemptions, loan principal/interest/penalties, repayments, allocations and reversals in one chronological statement; opening/closing balances and schedules | Statement totals reconcile independently to all subledgers and GL; date boundary, pagination, branch and tenant negative tests |
| Groups/chama | Group lifecycle, member roles and approvals, contribution plans, group ledger, meetings, attendance, quorum, ballots, resolutions and audit | Group-level isolation, concurrent contributions, quorum/voting eligibility, immutable ballot and resolution audit tests |
| Member self-service | Authenticated member-scoped portal; profile/KYC status, balances, statements, loan schedule/applications, notices, requests and consent/preferences; no staff privileges | Member cannot enumerate another member or tenant; browser/API integration and accessibility tests |
| Notifications | Event/outbox creation in the same business transaction; consent and channel preferences; authenticated callbacks; provider message IDs and final delivered/failed receipts; retries, expiry and dead-letter recovery | Callback signature/replay tests, duplicate receipt tests, worker restart/retry and provider sandbox receipts |
| M-Pesa/bank collections | Initiate through approved provider adapter; verify callback signature/token and provider transaction ID; validate amount/currency/recipient/reference; idempotently post only provider-confirmed collections; settlement statement matching | Provider sandbox callback tests, spoof/replay/duplicate/amount-mismatch rejection, settlement-to-member-ledger-to-GL reconciliation |
| Database/release assurance | PostgreSQL migration chain; FORCE RLS and tenant/branch policy checks; row locks and transaction integrity; least-privilege grants; backup restore; monitoring; isolated staging; role-based UAT | Disposable PostgreSQL CI, concurrent race tests, NOBYPASSRLS cross-tenant tests, restore rehearsal, staging smoke/UAT sign-off and deploy evidence |

## Non-negotiable accounting and security invariants

1. A client-supplied payment reference, browser redirect, staff note or provider request acceptance is not proof of settled funds.
2. Financial source records and posted ledger/journal entries are append-only. Corrections use linked, authorized compensating transactions.
3. Every posting is idempotent, tenant- and branch-scoped, currency-consistent and balanced. A business event and its outbox/audit record commit atomically.
4. Every approval is maker-checker; a requester cannot approve their own request. Product, dividend, restructure, write-off and member-exit changes require explicit authority.
5. Concurrent withdrawals, redemptions, contributions, allocations and accrual runs must lock/recheck the authoritative rows or use equivalent serializable constraints.
6. Database RLS is defense in depth, not a replacement for API membership/branch authorization. Test with a non-owner, NOBYPASSRLS runtime role.
7. No production migration, provider credential, live collection, payout or deployment is part of this branch's development acceptance.

## Current known baseline

- Existing tenant/branch-scoped member register, protected KYC review and append-only savings/share ledger.
- Existing savings withdrawal approval and a member statement for the savings/share ledger only.
- Existing loan products, application assessment/approval, guarantor/collateral workflows, disbursement/repayment evidence and loan schedule/accounting foundations.
- Added a read-only tenant/branch-scoped `/api/v1/sacco/loan-arrears` ageing report and SACCO workspace panel. It separates due-today, 1–30, 31–60, 61–90 and over-90-day contractual installment balances; it excludes future and waived installments and derives amounts from unpaid contractual schedule rows.
- Added `/api/v1/sacco/members/{member_id}/consolidated-statement` and a workspace action to combine the member's savings/share period activity with current active/settled loan balances and contractual schedules. It labels loan balances as current (not historical as-of-period balances) to avoid misrepresenting present-day loan state as a historical figure.
- Added Daraja STK savings collection at /api/v1/integrations/mpesa/sacco/members/{member_id}/savings/stk-push. The intent is linked to a tenant/branch-scoped savings transaction; only the validated callback (correlation, exact amount, payer phone, unique receipt and active member) posts one immutable member-ledger entry. Failed provider callbacks reject the pending transaction. This is code-level integration only; sandbox callback evidence, statement settlement matching and staging UAT remain outstanding.
- Shared M-Pesa statement import/reconciliation infrastructure exists elsewhere in OneCore, but it has not yet been wired and accepted for SACCO savings/share collections.
- Shared notification outbox/receipt infrastructure exists elsewhere in OneCore, but SACCO event wiring and end-to-end delivery receipts are not accepted here.

The arrears ageing report is a monitoring view, not an interest-accrual engine, penalty assessment, collections workflow, restructuring facility or write-off ledger. The consolidated statement currently exposes current loan balances alongside a date-filtered savings/share ledger; historical loan balance reconstruction and a single unified chronological loan/savings event ledger remain open. These foundations do **not** close the gaps in the table. In particular, loan interest/penalty accrual, arrears/restructure/write-off; dividends; group/chama governance; savings/share GL and bank reconciliation; and member self-service remain open until implemented and tested.

## Release gates

- [ ] All workstreams implemented through existing shared OneCore services where appropriate.
- [ ] Daraja SACCO savings collection callback tests, provider sandbox receipts and statement-to-member-ledger-to-GL reconciliation pass.
- [ ] New migrations have a single reviewed Alembic head and pass upgrade, downgrade/re-upgrade on disposable PostgreSQL.
- [ ] Backend, frontend, API integration, browser and concurrency suites pass on the exact PR head.
- [ ] RLS, tenant/branch negative tests and least-privilege runtime-role rehearsal pass.
- [ ] Source-to-subledger-to-GL and provider settlement reconciliations have zero unexplained differences.
- [ ] Backup restoration and recovery are rehearsed on isolated staging.
- [ ] Treasurer, manager, credit officer, auditor and member UAT sign-offs are recorded.
- [ ] Staging deployment and monitoring evidence reviewed.
- [ ] Production promotion explicitly approved.

Until every applicable gate is evidenced, Stage 24 remains open.
