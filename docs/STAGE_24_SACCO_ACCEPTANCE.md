# Stage 24 — SACCO and Financial Institution Operations

## Scope
Member registration and KYC; savings/share accounts; deposits and withdrawals; loan products, applications, guarantors, collateral, credit decisions, disbursements and repayments; dividends; member statements; accounting and bank reconciliation.

## Implemented in this increment
- Added `GET /api/v1/sacco/members/{member_id}/statement`.
- Statement access reuses the active tenant membership, SACCO read permission and branch-scoped member lookup.
- Optional inclusive `from_date` / `to_date` filters are supported; inverted ranges return HTTP 422.
- Opening and closing balances are calculated from immutable signed savings/share ledger entries, not mutable balance columns.
- Statement rows include transaction references, type, debit/credit, signed amount, currency and timestamp.
- Statement results are capped at 5,000 rows and explicitly report truncation.
- Added regression tests for ledger-to-statement balance parity, pending withdrawals not being presented as posted activity, tenant isolation, date-range validation and route registration.
- Exposed the statement action in the existing SACCO workspace and updated module status documentation.

## Existing capabilities reused
- Encrypted KYC identity data, reasoned access audit and four-eyes KYC decisions.
- Tenant/branch-scoped member register and append-only savings/share subledger.
- Withdrawal approval with separate requester/approver and balance recheck under member-row lock.
- Loan products and origination, guarantors/collateral, affordability assessment, credit decisions, verified disbursement, scheduled repayments and loan GL posting/reconciliation.
- M-Pesa STK repayment initiation and callback evidence is not equivalent to settlement until independently verified through the loan repayment workflow.

## Remaining blocking implementation
- Savings product definitions, account terms, minimum balances, fees, interest and withdrawal notice/limit rules.
- Share redemption, member exit and compensating reversal workflows.
- Savings/share general-ledger journal posting, cashbook controls and bank-statement reconciliation.
- Dividend declarations, eligibility snapshots, allocation, approval and payout reconciliation.
- Advanced loan approval matrices, interest/penalty accrual, arrears, restructuring and write-offs.
- Consolidated statements including loan schedules, outstanding principal/interest and downloadable PDF delivery.
- Member self-service portal and verified statement notification delivery.
- Group/chama operations, contributions, meetings, voting and resolutions.
- Provider-confirmed M-Pesa/bank savings collections and settlement reconciliation.
- PostgreSQL concurrency, RLS/runtime-role, migration/restore tests; staging deployment; finance/treasurer/member UAT.

## Verification
Run from `apps/api`:
```bash
python -m pytest -q tests/test_sacco_membership.py tests/test_sacco_savings_ledger.py tests/test_sacco_loans.py
python -m pytest -q tests/test_postgres_sacco_rls_behavior.py tests/test_postgres_sacco_ledger_rls_behavior.py tests/test_postgres_sacco_loan_rls_behavior.py
python -m pytest -q
```

Frontend:
```bash
pnpm lint
pnpm typecheck
pnpm build
```

CI execution, disposable PostgreSQL evidence, actual provider settlement, financial close, staging and role-based UAT must be attached before Stage 24 is accepted. No production database, secrets or deployments are modified by this increment.
