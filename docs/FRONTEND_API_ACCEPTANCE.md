# Frontend-to-API acceptance

## Scope

The browser application must use the existing OneCore FastAPI service as its only business-data boundary. It must not connect directly to PostgreSQL or expose service-role/database credentials. All protected requests use the signed-in user's bearer token; organization and branch selection are sent as context headers and are still validated by the API.

## Automated coverage added

The frontend Vitest suite covers the browser API-client contract:

- Authenticated GET requests include bearer identity, active organization and active branch context.
- JSON mutations preserve the same identity and tenant context.
- An absent branch selection does not send a stale branch header.
- Public requests omit browser identity and tenant headers and set `credentials: omit`.
- Multipart uploads include bearer/tenant context and let the browser generate the multipart content type boundary.
- Structured API errors preserve status and response details for permission/error UI.
- An unset API base URL fails before attempting a network request.

The backend CI workflow starts the migrated FastAPI application against its ephemeral PostgreSQL service and runs the live frontend integration suite with `VITE_ONECORE_API_URL` pointing to that service. The live suite checks:

- `/health` and `/ready` report operational readiness.
- An unauthenticated `/auth/me` request is rejected with HTTP 401 or 403.
- The public product catalogue endpoint returns a valid array and typed product fields.

These automated tests are necessary API-client and live-service contract checks. They are not a substitute for authenticated browser UAT or provider acceptance.

## Required staging acceptance before release

Run these checks against the isolated staging API and staging database with two test organizations (A and B), at least two branches in A, and test users with different roles:

1. Sign in as a customer user; complete MFA if enabled; reload the browser; verify the session and active organization resolve correctly.
2. Select organization A and branch A1. Read and create a harmless test record. Confirm the API receives the bearer token and both context headers.
3. Switch to branch A2 and verify branch-scoped lists and writes use A2 only. Switch back and verify A1 records remain isolated.
4. Switch to organization B. Verify the prior branch is cleared and no A records are displayed or mutable.
5. Revoke the test user's membership in A; refresh the workspace and verify the stale organization selection is removed and API access is denied.
6. Use a read-only role and a role without a module entitlement. Verify UI actions are hidden/disabled where appropriate and direct API requests are rejected server-side.
7. Upload and download a staging-only file. Verify tenant/branch metadata, authorization, content type, and that a second tenant cannot retrieve it.
8. Exercise one representative create/read/update/approve lifecycle for finance, HR/payroll, POS, inventory/procurement and the selected industry module. Verify persisted state by reading it back through the API, not by inspecting UI optimistic state alone.
9. Exercise an API timeout, 401, 403, 404, 409 and 5xx response. Verify useful user-facing errors, no accidental duplicate mutation, and correct re-authentication behavior.
10. Confirm browser network traffic contains no direct database host, service-role key, provider secret, or unapproved cross-tenant payload.
11. Capture browser console/network logs, API request IDs, database test IDs, exact frontend/backend commit SHAs, date, tester and pass/fail result. Redact tokens and personal data.

## Release decision

Do not mark frontend-to-API acceptance complete until the live PostgreSQL CI run is green and the authenticated two-tenant staging UAT above has dated evidence. The live CI service uses an ephemeral test database; it does not prove the Render staging service, production database, live payment providers, physical card terminal or customer UAT.

Never use production customer or patient data as staging fixtures. Do not deploy or migrate production as part of this acceptance test.
