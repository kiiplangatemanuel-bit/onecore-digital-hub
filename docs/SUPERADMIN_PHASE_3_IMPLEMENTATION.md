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

## Repository constraints preserved

- The canonical private administration routes remain `/admin/login` and `/admin`, as required by `AGENTS.md`. They are not added to public navigation, sitemap or search metadata.
- No authentication routes, token claims, MFA policy, bootstrap identities, database schema or migrations were changed.
- No generated TanStack Router files were edited by hand; the normal frontend build must regenerate and validate the route tree.
- No app-side divergent files were overwritten.

## Remaining Phase 3 acceptance work

- Complete structured, task-specific management screens and mutation flows for each administration area; this increment establishes permission-aware navigation and live API-backed read views.
- Reconcile and safely synchronize the canonical root frontend with the independently divergent `apps/web` copy.
- Run frontend lint, format, build, unit tests and browser E2E.
- Run backend authorization tests for every listed endpoint and negative tests for non-platform roles, revoked permissions, and cross-tenant access.
- Validate the existing privileged login/MFA and session revocation flow in a test environment.
- Keep this increment unmerged until required CI and security acceptance gates pass.

## Safety

No production data, MFA factor, secret, database, deployment, or authentication configuration was changed.
