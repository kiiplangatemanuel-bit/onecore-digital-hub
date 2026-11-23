# Financial Institutions and Platform & Intelligence — integrity gap audit

**Reviewed source ref:** `main` at `9d12cd09065b9ed096c292b4b384758a8261077e`  
**Review date:** 2026-11-23  
**Status:** Source inspection completed; implementation acceptance is blocked.  
**Safety:** This audit does not authorize production database changes, production migrations, live payment transactions, worker enablement or deployment.

This document records the gaps found while checking the integrated workflows:

- Financial Institutions: members → accounts → deposits → loans → repayments.
- Platform & Intelligence: organisations → subscriptions → permissions → AI → analytics.

A route, model, UI resource or passing unit test is not by itself proof that dependent records remain consistent through a complete browser → API → PostgreSQL workflow.

## 1. Financial Institutions

| Lifecycle area | Source-level evidence | Gap / release condition | Status |
|---|---|---|---|
| Members and KYC | Tenant/branch-scoped member API, protected KYC detail access, independent review and audit events in `apps/api/app/api/sacco.py` | Prove full browser workflow and two-tenant/multi-branch isolation using PostgreSQL NOBYPASSRLS runtime role | NOT ACCEPTED |
| Savings and share accounts | Immutable signed member ledger, derived balances, idempotency and independent withdrawal approval | Deposits/share contributions and approved withdrawals currently post to the member subledger only. `SACCO_SAVINGS_LEDGER.md` explicitly states that GL integration, provider settlement verification, reversals and cashbook reconciliation remain separate work. Add account mappings and atomic balanced GL journals; do not mark a typed reference as settled cash | GAP |
| Loan origination | Product validation, affordability assessment, guarantor/collateral evidence and independent credit approval | Prove lifecycle and concurrency against PostgreSQL; preserve separation of creator, assessor, approver and disbursement reviewer | NOT ACCEPTED |
| Loan disbursement | Full-principal evidence is submitted by one actor and verified by a separate treasurer; schedule activates after verification | This is staff-reviewed evidence, not a provider-confirmed transfer. Add provider/bank statement confirmation and full source-to-GL/bank reconciliation before describing it as settled | GAP |
| Loan repayments | Due-first allocation, partial installments, immutable allocations, balanced shared-GL posting, tenant/branch mapping and reconciliation endpoint | M-Pesa callback creates pending evidence only; independent review is still required before allocation and posting. Provider statement reconciliation, reversals/refunds, penalties/arrears, advance settlement and early payoff remain outstanding | PARTIAL |
| Financial statements | Shared accounting and member/loan balances exist | Reconcile member savings/share liabilities, loan principal, interest, cash clearing, bank statements and GL control accounts across the entire lifecycle | NOT ACCEPTED |

### Required Financial Institutions invariants

1. Every posted member transaction must have exactly one immutable source record and a unique source-to-GL posting reference.
2. Savings/share deposits must not be treated as externally settled until cash/bank/provider evidence is verified.
3. Every journal must balance by currency and fiscal period; account ownership, account type, branch and open-period rules must be checked server-side.
4. Repayment allocation must never exceed the verified receipt or contractual due balance; allocation and journal posting must commit atomically.
5. Reversals must be new, independently authorized compensating records linked to the original transaction; posted history is never overwritten.
6. Replayed idempotency keys with identical payloads return the original result; changed payloads return conflict.
7. Concurrent withdrawals, repayments and disbursement decisions must lock the relevant member/application/installment rows and preserve valid balances.
8. All reads and writes must derive tenant identity from authenticated membership and enforce authorised branch scope in both API queries and PostgreSQL RLS.

## 2. Platform & Intelligence

| Lifecycle area | Source-level evidence | Gap / release condition | Status |
|---|---|---|---|
| Organisation registration/provisioning | Organisation registration, tenant membership, branch and provisioning foundations exist | Verify one registration request creates exactly one organisation, initial owner, tenant context, default configuration and provisioning event; retry and partial-failure recovery need browser-to-DB proof | NOT ACCEPTED |
| Subscriptions | Plan/subscription records, payment evidence, platform review, verified activation/renewal and entitlement resolver exist | Automatic renewal is deliberately disabled without a recurring mandate. Plan changes are review/payment workflows. Prove end-to-end invoice/receipt/refund/cancellation/expiry/grace-period and entitlement transitions; duplicate requests and concurrent payment reviews require PostgreSQL evidence | PARTIAL |
| Permissions and entitlements | Shared `active_membership` resolver checks mapped business routes against permissions and effective plan/module/product entitlements | Verify every machine-to-machine route, signed callback and worker action has an explicit auth/entitlement policy; prove revocation takes effect immediately and cannot be bypassed through direct API calls | PARTIAL |
| AI approvals and execution | API owns job claims, tenant/branch context, authorization, provider credentials, DB transactions and audit; worker is API-only and has no database credentials | Runtime worker provisioning/heartbeat and approved-job execution are not established by repository files alone. Keep execution disabled until staging proves approval revalidation, duplicate tick safety, retries, terminal failures and audit evidence | BLOCKED |
| Analytics | `apps/api/app/modules/business-intelligence-and-advanced-analytics/module.json` declares `status: scaffold`; README says scaffold only | No production cross-module report builder, scheduled exports, predictive analytics or unified BI acceptance. Implement tenant/branch-scoped read models, source lineage, permission-aware aggregation, export controls and reconciliation before claiming this capability is complete | GAP |

### Required Platform & Intelligence invariants

1. Organisation provisioning must be idempotent and recoverable; retries must not create duplicate organisations, owners, branches or setup records.
2. Subscription status, verified payments, plan snapshots, product/module entitlements and API authorization must transition consistently in one transaction or through a durable, replay-safe workflow.
3. A payment reference supplied by an organisation is pending evidence, not proof of provider settlement. Only a verified reviewer/provider event can activate paid entitlement.
4. Entitlement and permission checks are server-side. Browser-hidden navigation is not authorization.
5. Revocation, suspension, expiry and branch-scope changes must invalidate access on the next protected request, including AI jobs and machine routes.
6. AI jobs execute only after approval and execution-time revalidation. Worker credentials are limited to authenticated HTTPS access to the existing API; no DB or provider secrets are placed on the worker.
7. Analytics must use tenant/branch-scoped source queries, enforce row/column permissions, preserve source IDs and report parameters, and record exports/access in audit logs.

## 3. Cross-category transaction contract

For every lifecycle transition that changes more than one domain record:

- Lock the authoritative source row and any balance/sequence rows that can be concurrently changed.
- Validate authenticated tenant, active membership, branch scope, role, permission, entitlement, state transition, currency, account ownership and fiscal period.
- Persist the business state, immutable ledger/source-to-journal rows, audit event and transactional outbox event in one database transaction.
- Enforce unique idempotency/source keys and composite tenant foreign keys at the database layer.
- Publish external notifications/provider actions only after commit via durable outbox; never hold a DB transaction open across external network calls.
- On failure, roll back every in-transaction write. External provider actions must use signed callbacks, stable correlation IDs and reconciliation rather than pretending to share a PostgreSQL transaction.
- Expose a reconciliation endpoint/report with source ID, tenant, branch, currency, expected/posted totals, journal ID, variance and exception reason.

## 4. Acceptance matrix

| Test | Minimum required evidence |
|---|---|
| Browser → API → PostgreSQL | Real browser against test frontend and test API, disposable PostgreSQL, request IDs and persisted-row assertions |
| Duplicate/idempotency | Same-key replay returns original result; changed-payload replay returns conflict; no duplicate ledger/journal/outbox rows |
| Concurrency | Parallel requests for the same member/account/loan/subscription cannot overdraw, double-allocate or create duplicate active workflows |
| Tenant isolation | Two organisations; cross-tenant list/detail/read/write/export/identifier substitution all denied under NOBYPASSRLS |
| Branch isolation | At least two branches per organisation; unauthorized branch access denied for lists, detail, transitions, reports, exports and background work |
| Accounting | Debits equal credits; member subledgers reconcile to GL control accounts; cash clearing reconciles to verified provider/bank evidence |
| Maker-checker | Creator/requester/assessor cannot approve or verify their own sensitive operation; approval revocation/expiry is rechecked |
| Audit | Actor, tenant, branch, action, source ID, decision/reason, timestamp and resulting journal/job references are present |
| Recovery | Injected failure rolls back DB writes; retry recovers once; outbox/provider retry cannot duplicate an external effect |
| Regression | Existing member, lending, subscription, permission, AI and workspace workflows retain expected behavior |

## 5. Environment and release gates

- All integration, migration, concurrency, RLS and E2E tests run against disposable PostgreSQL or isolated staging—not production.
- Confirm the API DB role is non-superuser and NOBYPASSRLS; inspect ENABLE/FORCE RLS and actual policies for every relevant table.
- Production RLS migration readiness and role grants require a separate reviewed deployment window; this audit does not run or authorize them.
- Restore a backup into an isolated recovery database and run integrity checks before production release.
- CI runner allocation must be healthy and actual job steps must execute. A run object with zero runner assignment is BLOCKED, not PASS.
- Keep AI execution and live provider transactions disabled until their own staging/provider acceptance is signed off.
- No production promotion until all evidence is attached to the release candidate and independently reviewed.

## 6. Current decision

**NOT READY for complete Financial Institutions or Platform & Intelligence production acceptance.**

This audit identifies and makes explicit the known gaps; it does not claim to implement the missing GL integration for savings/share transactions, provider settlement, full subscription commercial lifecycle, production AI worker runtime, or the BI module. Those require separate code increments, disposable-PostgreSQL tests, browser E2E and review evidence. Do not close these gaps by changing status labels or documentation alone.
