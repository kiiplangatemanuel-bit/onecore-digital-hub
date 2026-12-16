# OneCore Tenant Isolation and Database Security

## Tenant isolation

OneCore is a multi-tenant business operating system. Every organisation-owned record is scoped by `organization_id`; branch-owned records also carry `branch_id`. The authenticated membership determines the active organisation, role, module entitlement, and permitted branch scope.

## PostgreSQL row-level security

Tenant isolation is enforced in PostgreSQL with Row-Level Security (RLS), not only in API query filters. Tenant-owned tables enable and force RLS. Policies compare each row's `organization_id` with the verified `app.organization_id` session setting. Restrictive branch policies enforce `app.branch_scope`, allowing only the selected/authorised branches and organisation-wide records where the policy permits them.

The API runtime and CI test runtime use NOBYPASSRLS roles. Migrations create tenant and branch policies for `onecore_api` and `onecore_ci_runtime`; migration owners remain separate from runtime access. The CI suite upgrades a clean PostgreSQL database, downgrades and re-upgrades it, provisions an isolated NOBYPASSRLS role, and runs cross-tenant and cross-branch isolation tests.

## Request authorisation

- `app/core/tenancy.py` resolves the authenticated organisation and branch scope and sets verified database context.
- `app/core/authorization.py` maps API paths to OneCore solution entitlements and applies role permissions.
- Every API operation must validate organisation, branch, module entitlement, and action permission before reading or mutating tenant data.
- Background callbacks use verified organisation/branch context and token-bound provider references.
- Audit records capture sensitive finance and approval actions.

## Education finance

University fee structures, invoices, payment instructions, and receipts are tenant/branch scoped. The education finance migration adds RLS to fee structures, fee lines, and fee payments. Student self-service routes are restricted to the authenticated student's linked record. Finance officer and approver actions use distinct roles and maker-checker controls.

Never bypass RLS, reuse another organisation's identifiers, or trust a client-supplied organisation or branch identifier.
