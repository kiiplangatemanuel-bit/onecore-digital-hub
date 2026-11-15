# Workspace access, permissions, branch context and dashboard implementation

Updated: 14 November 2026

This document records the current implementation increment on the draft PR. It does not claim that every API route, every branch-aware query, or all 75 master-specification categories are complete.

## Implemented

### Server-side module entitlement enforcement

- The shared FastAPI `active_membership` dependency resolves operational API paths to module keys, including CRM, finance/accounting, billing, inventory, procurement, POS, school, hospital/healthcare, pharmacy, laboratory, SACCO, property, hotel, restaurant, industry, HR/payroll, documents, developer, reports, workflows and AI.
- Operational requests using that dependency must pass an effective module read grant and an active, unexpired subscription with an explicit plan entitlement. Missing or malformed plan entitlements fail closed.
- HTTP operations are mapped to read/create/update/delete/manage actions and checked against the effective permission policy before the endpoint handler runs. Existing endpoint-specific maker/checker and specialist role checks remain additional controls.
- Additional route families now covered include pharmacy/laboratory claims and billing, M-Pesa collections/settlements, subscription billing, tenant branches/members/invitations/domains/branding and integrations.
- This protects direct API requests as well as frontend navigation. Public callbacks, platform-only routes and custom-auth endpoints that do not use `active_membership` still require separate inventory and explicit controls.

### Administrator-managed permissions

- Migration `0075_tenant_permission_matrix` creates `organization_role_permissions` and `membership_permission_overrides`, including tenant foreign keys, unique tenant-scoped keys, forced RLS and least-privilege grants to `onecore_api`.
- The migration merges the workflow-email and subscription-price migration branches. It has passed clean PostgreSQL upgrade in CI; it has not been applied to production.
- Organization administrators can read and replace a role's complete permission matrix, list a member's overrides, set explicit allow/deny overrides with a reason, and remove overrides.
- Effective permission precedence is member override, organization role matrix, then existing least-privilege role default. A member's explicit deny wins over a role grant.
- Permission changes create audit events. The organization-admin role is protected from role-matrix replacement, and administrators cannot override their own or another organization-admin membership.
- Existing specialist route guards remain in force. The permission matrix does not bypass maker/checker, payroll segregation, or other domain-specific authorization.

### Dynamic workspace navigation and branch context

- Workspace landing and module pages render their sidebar from backend-authorized modules. The permissions editor is exposed to organization administrators through that same dynamic navigation.
- The workspace provides a branch selector. The API client sends `X-Branch-ID`; CORS allows the header; the server verifies that the selected branch is active, belongs to the selected organization and is within the membership's assigned branch scope.
- Shared `branch_scope_ids` / `can_access_branch` helpers narrow branch-aware queries to the selected branch while preserving organization-wide rows with a null branch.
- Changing organization clears the selected branch. Changing branch invalidates cached workspace queries so the UI reloads data under the new context.

### Role-specific dashboard

- Added `GET /api/v1/workspace/dashboard`.
- The API returns KPIs only for modules the member can access under the active subscription and permission policy. Current aggregates include sales leads, overdue invoices, draft journals, active products, today's POS sales, active employees, pending leave requests and learner records, with shared-record counts for other industry modules.
- KPI queries include organization and selected-branch filters where the underlying model is branch-aware.
- Assigned workflow tasks are shown only when the organization has the workflow entitlement and the task is assigned to the current user or role. Overdue assigned approvals and active organization/global notices are surfaced as alerts.
- The workspace landing page displays the returned KPIs, task queue and alerts.

## Verification evidence

For commit `120d173f3f1244c7675c5731e9f01fb40a5f7e65`:

- Frontend CI passed.
- Backend CI passed: **560 tests passed, 8 warnings**.
- All Alembic heads upgraded successfully against clean PostgreSQL.
- Least-privilege runtime role provisioning, NOBYPASSRLS tenant-isolation tests and API authorization tests passed.
- CI backup dump, checksum and restore rehearsal passed against a disposable CI PostgreSQL database.
- FastAPI startup and frontend API-client-to-backend integration verification passed.

The CI restore rehearsal is not a restore of a production Supabase backup into a separate recovery project. It is automated disposable-database evidence only.

## Remaining work and release gates

1. Complete a route-by-route inventory for every business API, including custom authentication, public/provider callbacks and platform-only exceptions. Add direct HTTP denial tests for every mapped module.
2. Audit every list, detail, write, report, export, aggregate, background job and integration callback for selected-branch filtering. The shared helpers do not automatically filter handlers that bypass them.
3. Continue end-to-end implementation of all 75 specification categories. The catalog is a scope index, not proof of completed workflows. A category is complete only when its data model, API, UI, permission checks, validation, audit, integration, automated tests, monitoring, deployment and UAT evidence are reviewed.
4. Run authorized provider sandbox transactions and callback/reconciliation tests for M-Pesa, KRA eTIMS, SHA/AfyaLink, banks, email, object storage and malware scanning when approved credentials and provider specifications are available.
5. Restore a production backup into a separate, isolated recovery database, verify integrity and record recovery time. Never restore over production.
6. Obtain recorded customer UAT across organizations, branches, administrator/manager/approver/ordinary-user roles, maker/checker, MFA, finance, documents, notifications and integrations before release.

## Deployment policy

Keep this work on the draft PR. Do not merge or deploy to production, run migrations against production, or use production credentials for staging validation. A separate staging database and any billable staging infrastructure require explicit approval.

## Branch context enforcement increment

- Added migration `0076_branch_scope_rls` after the merged permission-matrix head.
- The migration discovers every public table containing a `branch_id` column and adds a PostgreSQL **restrictive** RLS policy for `onecore_api`. Restrictive policies combine with existing tenant policies using AND, so they narrow rather than replace tenant isolation.
- Interactive tenant requests set `app.branch_scope` from the verified membership. Selecting one branch narrows it to that branch; no selection preserves only the membership's assigned branches; an empty scope exposes only organization-wide rows with a null branch.
- Trusted internal tenant jobs receive an explicit all-branch scope only after setting verified organization context. The database transaction hook reapplies branch scope after transaction boundaries.
- API readiness now fails if any branch-owned table lacks the restrictive branch policy.
- Developer API key management and webhook APIs are brought under the developer module entitlement and branch context. The API-key authenticated organization endpoint revalidates the key owner's current membership, module entitlement and permission before returning data.
- The workspace already exposes a live module-filtered navigation rail and role dashboard. Branch switching updates the request header and invalidates cached workspace queries.

### Not yet release-complete

- The migration has not been applied to production. It must first pass clean PostgreSQL migration and branch-isolation tests in CI/staging.
- The 75 specification categories still require a route-by-route functional audit and acceptance evidence; a shared record count or UI tile is not proof that a category is complete.
- Backup restoration and customer UAT remain release gates, not assumed successes.

## CI verification update (15 November 2026)

PR #25 head 6b668a8b842d4f878a089e11ebc8bbd2375fc298 passed backend CI run 43686978338: 567 tests, clean PostgreSQL migration to all heads, branch/tenant RLS, disposable backup checksum verification and isolated restore, FastAPI readiness and two frontend-to-backend API integration tests. Frontend CI run 43686978397 also passed. These are CI-only results, not production restore or customer UAT evidence.

The branch-scope policy is deliberately restrictive and targets only the least-privilege `onecore_api` runtime role; all existing tenant policies remain in force. The dashboard branch filter also handles organization-wide catalog models that do not define `branch_id`. The route audit covers mapped tenant business API routes. Token-bound provider callbacks and opt-out endpoints are explicit exceptions, while the public portal route family remains a separate authorization surface requiring further category-level review.

## Latest implementation changes

- `0076_branch_scope_rls` now targets `onecore_api` explicitly rather than PUBLIC, keeping the new restrictive policy scoped to the application runtime role while preserving all existing tenant policies.
- Branch-scope validation rejects empty list elements, duplicates and malformed branch identifiers before writing transaction-local PostgreSQL context.
- Dashboard branch filtering skips branch predicates only for models that genuinely have no `branch_id` (organization-wide catalog records); branch-owned data remains filtered by query predicates and PostgreSQL RLS.
- Added regression coverage for the runtime-role policy target, branch context validation and dashboard handling of organization-wide models.
- Latest head after these changes: `6a1dfe7ddd86893db74bbfa543c25a0b30e81e14`. Backend and frontend CI are running; results are pending.
