# Access control and workspace implementation increment

Updated: 14 November 2026

This increment moves authorization enforcement into the shared FastAPI tenant-membership dependency. It is a security improvement, not a declaration that the complete master specification is finished.

## Implemented in this increment

- Business API paths in the central route map resolve to a module key (CRM, finance/accounting, billing, inventory, procurement, POS, school, hospital/healthcare, pharmacy, laboratory, SACCO, property, hotel, restaurant, industry, HR/payroll, documents, developer, reports, workflows and AI).
- Requests that use `active_membership` must pass both the static role-to-module grant and an active, unexpired subscription whose plan explicitly includes that module. Missing or malformed entitlements deny access.
- This check runs for direct API requests as well as browser navigation. Frontend-only hiding is no longer the only module boundary.
- `X-Branch-ID` is accepted by CORS and the API client. The tenant dependency verifies that the branch is active, belongs to the selected organization, and is inside the caller's assigned branch scope.
- The verified branch is propagated into the membership authorization helpers. Branch-aware handlers using `branch_scope_ids` now narrow their queries to the selected branch; organization-wide records with a null branch remain visible.
- The workspace exposes a branch selector, and module pages render a sidebar from the backend-authorized module list.
- Unit tests cover path-to-module resolution, selected-branch narrowing and organization-wide records.

## Security boundary and known limitations

- This module gate applies to operational endpoints that depend on `active_membership`. Public callbacks, platform-only routes, and endpoints with custom authentication must be reviewed separately; the route map is not a substitute for a complete route inventory.
- Selected branch filtering is applied automatically only in handlers that use the shared `branch_scope_ids` / `can_access_branch` helpers. Each business handler must be audited and tested for selected-branch query filtering, especially custom list queries, aggregates, exports and background jobs. Do not represent branch context as fully enforced until that audit passes.
- Role grants are still code-defined. Organization administrators cannot yet edit a permission matrix, and per-member allow/deny overrides are not yet implemented. Existing action checks remain in place.
- The sidebar is currently rendered on module pages for module configurations known to the frontend. The workspace landing page still needs to become the common application shell with the same sidebar and global navigation.
- Role-specific dashboards, KPI calculations, task queues and alert aggregation are not part of this increment.
- The 75 master-specification categories still require a category-by-category implementation and evidence audit. Existing scaffold status must not be counted as a functional workflow.
- Provider integration evidence, isolated backup restore rehearsal and customer UAT sign-off remain release gates. No production database, production service or production deployment was changed by this increment.

## Required next increments

1. Complete route inventory and add entitlement tests for every business endpoint, including custom-auth and callback exceptions.
2. Add persisted organization role permissions and per-membership permission overrides, with audited admin APIs, precedence rules (member deny > member allow > role deny > role allow > safe defaults), migration/RLS tests and a guided administration UI.
3. Complete selected-branch enforcement across every list, detail, write, report, export, aggregate, background job and integration callback.
4. Promote the dynamic sidebar into the common workspace shell; add role-specific dashboards backed by tenant/branch-filtered KPI, task and alert APIs.
5. Map all 75 categories to concrete API contracts, UI workflows, data models, authorization rules, integration dependencies and acceptance tests. A category is complete only when end-to-end persistence and negative authorization tests pass.
6. Produce integration sandbox/callback/reconciliation evidence, restore a production backup into a separate recovery database, and obtain recorded customer UAT approval before release.

## Deployment policy

Keep this work on the draft PR. Do not merge, deploy to production, run migrations against production, or use production credentials for staging validation. Staging requires a separate database and explicitly approved staging infrastructure.


## Persisted permissions increment

- Added `organization_role_permissions` and `membership_permission_overrides` with unique tenant-scoped keys, foreign keys, forced RLS, and explicit least-privilege grants to `onecore_api`.
- Added organization-admin APIs to read and replace a role's complete permission matrix, list a member's overrides, set an explicit allow/deny override with a reason, and remove an override.
- Permission precedence is member override, then organization role matrix, then the existing least-privilege role default. Explicit member deny therefore wins over role allow.
- The shared tenant dependency now binds verified user and organization context before reading RLS-protected subscription/permission records, then enforces module read access and the HTTP operation's action. Existing endpoint `require_permission` guards receive the resolved effective action set, so persisted grants are not rejected by the former static-only helper.
- Workspace access now derives visible modules from the effective permission matrix intersected with subscription entitlements.
- Org-admin role defaults are protected from role-matrix replacement; an administrator cannot override their own or another org-admin membership. All changes create audit events.
- Added migration `0075_tenant_permission_matrix`, which merges the existing 0074 workflow and 0073 subscription-price branches. It is code only and has not been applied to production.

### Remaining validation for this increment

- Backend CI must pass migration-head upgrade against clean PostgreSQL, tenant RLS tests, API authorization tests and restore rehearsal.
- Every business router still needs a complete route inventory, including custom authentication and callback exceptions. The central route map is not yet proof that every business API path has been classified.
- A guided frontend permissions editor is still required; the current increment exposes audited APIs and the backend contract only.
