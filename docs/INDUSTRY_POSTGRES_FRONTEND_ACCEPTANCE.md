# Industry PostgreSQL and frontend acceptance gate

This gate is for isolated staging/test tenants only. Never run mutating acceptance workflows against the production database or live payment providers.

## Implemented automated coverage

- `apps/api/tests/test_postgres_tenant_rls_behavior.py` exercises the restricted PostgreSQL runtime role and now seeds representative `industry` records for school, hospital, pharmacy, laboratory, SACCO, property, hotel, restaurant and services. It verifies tenant A cannot read tenant B's records and cleans up only its own fixtures.
- `apps/api/tests/test_industry_workflows.py` covers industry lifecycle transitions, branch relationships, linked hotel/property/restaurant workflows, service scheduling and recurring billing.
- `apps/web/src/test/industry-workflow-acceptance.test.ts` verifies the workspace exposes the nine requested industry families plus the general industry workspace, including a dedicated Services Management workspace with catalogue, bookings, job cards, technicians, quotations, contracts, recurring billing and customer support resources.

These tests are implementation coverage, not evidence that the PostgreSQL-only test has run on the current branch or that customer UAT has passed.

## Required CI commands

Backend:
```bash
cd apps/api
python -m pytest -q tests/test_industry_workflows.py tests/test_postgres_tenant_rls_behavior.py
```

Frontend:
```bash
cd apps/web
pnpm test -- src/test/industry-workflow-acceptance.test.ts
pnpm build
```

The PostgreSQL RLS test requires a disposable PostgreSQL database and the restricted `ONECORE_CI_RLS_ROLE` provisioned by the CI workflow. A SQLite pass is not a substitute.

## Staging browser acceptance

Use two isolated organizations, at least two branches in organization A, and separate staff accounts with different branch permissions. At desktop and mobile widths:

1. Sign in as each organization and verify the correct industry workspace and module entitlement.
2. Create, read, update and transition representative records for school, hospital, pharmacy, laboratory, SACCO, property, hotel, restaurant and services.
3. Verify all create/update/transition requests reach the existing FastAPI API and refresh the affected query/cache; no workflow may be a local-only placeholder.
4. Attempt cross-tenant IDs and cross-branch IDs in list, detail, update, transition and linked-resource fields. Expect non-disclosing 404/403 and no mutation.
5. Verify makers cannot approve their own controlled financial or operational transactions.
6. Verify financial events post once to the shared ledger, duplicate requests remain idempotent, and the relevant industry reconciliation reports show the expected totals.
7. Capture browser console, network, API request IDs, audit rows and screenshots for each accepted flow.

## Industry source-to-ledger sign-off matrix

| Industry | Operational acceptance | Financial acceptance |
|---|---|---|
| School | Admissions, learners, classes, attendance, assessments, guardian access | Fee charges, receipts, allocations, receivables and GL |
| Hospital | Patient, appointment, encounter, orders, admission, transfer and discharge | Patient billing, receipts, pharmacy/lab charges and GL |
| Pharmacy | Prescriptions, dispensing, FEFO batches, returns, recalls and controlled stock | Stock movement, COGS, sales, supplier/AP and GL |
| Laboratory | Orders, specimen custody, QC, results, validation and report delivery | Test billing, receipts and GL |
| SACCO | Member/KYC, savings, loan approval, disbursement and repayment | Shares, savings, principal, interest, penalties, cash/bank and GL |
| Property | Properties, units, tenants, leases, rent and maintenance | Rent, deposits, arrears, receipts and GL |
| Hotel | Rooms, reservations, check-in/out, housekeeping and folios | Deposits, folio charges, payments, tax and GL |
| Restaurant | Menu, recipes, kitchen tickets, orders, waste and shift close | POS tenders, ingredient consumption, refunds, cash and GL |
| Services | Catalogue, booking, job cards, work orders, technician and contract lifecycle | Quotations, invoices, recurring billing, receipts and GL |

Each row requires a seeded fixture, end-to-end browser/API evidence, a balanced posted journal, duplicate/retry checks, tenant/branch isolation evidence and named UAT sign-off before the industry is accepted.

## Release status

- PostgreSQL tenant-isolation test: added; execution on the current PR is pending.
- Frontend industry configuration acceptance test: added; execution on the current PR is pending.
- Browser acceptance across all nine industry families: pending staging credentials and execution.
- Source-to-ledger reconciliation for all nine industries: partial; do not infer completion from the shared ledger reconciliation endpoint alone.
- Production migration or production data mutation: not authorized by this gate.
