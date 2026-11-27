# Superadmin Phase 3 — implementation increment

## Implemented

- Restored the canonical root-source Superadmin page imported by `src/routes/admin.index.tsx`.
- Kept the existing `/admin/login` route and password/MFA flow unchanged.
- The workspace validates the authenticated identity using `/api/v1/auth/me`, rejects non-platform roles, and fetches effective permissions from `/api/v1/admin/platform/permissions/me`.
- Navigation is derived from the returned effective permission set, including explicit user-level grants/revocations and the Root Superadmin wildcard. Backend endpoints remain the actual enforcement boundary.
- Clears persisted active organization and branch context before issuing platform requests, preventing stale tenant headers from leaking into the Superadmin workspace.
- Shows MFA status from the authenticated MFA status endpoint.
- Uses live API data only; unavailable API configuration and request failures are shown as errors, never replaced with demo data.
- Adds dashboard, organization, user, role, security, subscription, integration, audit, incident/operations, and Support Queue views, each bound to an existing API endpoint and its matching permission.
- Adds focused tests for role recognition, permission-derived navigation, wildcard behavior, and the Support Admin tab.

## Implemented in this increment

- **Organization lifecycle:** searchable/paged live tenant directory with status filters, member counts and reason-required suspend/reactivate actions. Mutations use `PATCH /admin/platform/organizations/{id}/status` and rely on backend `organizations.manage` authorization and audit recording.
- **User management:** searchable account directory, active-state filters, profile updates and suspend/reactivate actions. Suspension uses the existing backend endpoint, increments `auth_version` and invalidates previously issued access tokens. Self-suspension and Root Superadmin suspension are blocked; UI also hides unsafe self/peer-admin actions.
- **Platform role management:** live role catalogue and role permission display. Root-only role assignment uses `PATCH /admin/platform/users/{id}/role`; the API disallows self/root reassignment, clears stale permission overrides and increments `auth_version`.
- **Individual permission governance:** Root-only inspection and grant/revoke/inherit operations use the existing `GET/PUT /admin/platform/users/{id}/permissions` endpoints. Each operation requires a reason and is audited.
- **Support operations:** integrated the existing Support Inbox with ticket search/filtering, ticket detail and event history, status/priority updates, assignment, customer-visible replies, staff-only notes, notification review and failed-email retry. Mutation controls are hidden/disabled without `support.manage`; the API validates transitions, assignment eligibility and reasons.
- **Audit inspection:** searchable audit event list with optional organization filter and expandable event detail. The workspace deliberately does not expose audit deletion.
- **Frontend permission boundaries:** shared permission helper separates read-tab visibility from mutation permissions. Root-only role/override controls remain distinct from general user-management permissions.

## Acceptance coverage added or reused

- Frontend unit tests cover platform-role allowlisting, permission-derived navigation, wildcard behavior, read-vs-manage permission separation, and the exact existing API route families.
- Existing backend tests in `apps/api/tests/test_platform_admin_roles.py` cover the platform role catalogue, MFA requirement, Root-only role assignment, role-change audit/session invalidation, self/root reassignment denial, explicit least-privilege role grants, and persisted permission grant/revoke enforcement.
- Existing backend tests in `apps/api/tests/test_platform_commerce.py` cover organization status persistence/audit and user suspension, auth-version increment, self-suspension denial and Root Superadmin protection.
- Existing support tests and PostgreSQL RLS tests cover support route registration, internal-note isolation, support-specific RLS, and support-admin authorization boundaries.
- These tests still require a successful CI run on this branch before the implementation can be marked accepted. The first Vercel build inspected was from commit `901f64d` and failed on an existing escaped-newline syntax error in `apps/web/src/routes/app.hr-workforce.tsx`; that exact literal escape was repaired without replacing the app-only route. Subsequent Vercel status checks report a build-rate-limit failure, so the repaired latest source has not yet been built by Vercel.

## Repository constraints preserved

- The canonical private administration routes remain `/admin/login` and `/admin`, as required by `AGENTS.md`. They are not added to public navigation, sitemap or search metadata.
- No authentication routes, token claims, MFA policy, bootstrap identities, database schema or migrations were changed.
- No generated TanStack Router files were edited by hand; the normal frontend build must regenerate and validate the route tree.
- No app-side divergent files were overwritten.

## Remaining Phase 3 acceptance work

- Complete structured workflows for subscriptions, integrations, incidents, security case queues and the remaining platform operations sections; these still use the existing read views.
- Finish reconciliation of the independently divergent `apps/web` Superadmin implementation with the canonical root workspace. The deployed app copy already had a richer Superadmin route; this increment preserves it and applies targeted support-permission and lifecycle-safety fixes rather than overwriting it.
- Run frontend lint, typecheck, build, unit tests and browser E2E against this complete management increment.
- Obtain a successful backend authorization/RLS test run for every management endpoint, including negative tests for non-platform roles, revoked permissions, and cross-tenant access.
- Validate the existing privileged login/MFA and session revocation flow in a test environment.
- Keep this increment unmerged until required CI and security acceptance gates pass.

## Safety

No production data, MFA factor, secret, database, deployment, or authentication configuration was changed.
