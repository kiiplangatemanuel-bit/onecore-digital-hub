# Phase 4 — hardening, tests and smoke checks

## Scope

This phase follows the repository roadmap entry for Phase 4: hardening, tests and smoke checks. It is a release-quality increment, not a new feature or provider-integration phase.

## Implemented in this branch

### Backend smoke verification

Added `apps/api/scripts/smoke_check.py`, a standard-library-only, read-only API probe. It checks:

1. `GET /health` returns the expected OneCore API liveness payload.
2. Liveness responses include the required `X-Content-Type-Options`, `X-Frame-Options`, request correlation ID and Content-Security-Policy headers.
3. `GET /ready` returns the expected readiness payload. This endpoint already checks database connectivity and, in production, the least-privilege runtime role and forced tenant RLS controls.
4. An unauthenticated `GET /api/v1/auth/me` is denied with HTTP 401 or 403.

The probe does not send credentials, mutate data, execute provider transactions, expose response bodies, or read/print secret values. It accepts only an explicit API origin and bounded request timeout.

Usage:

```bash
cd apps/api
python scripts/smoke_check.py --base-url http://127.0.0.1:8000
```

Or set `ONECORE_SMOKE_BASE_URL`. Never point a destructive migration or restore test at production; this smoke probe itself is read-only.

### Automated acceptance

- Added unit coverage for the smoke probe's success path, security headers, readiness failure, anonymous-auth denial, and unsafe base URL rejection.
- Backend CI now runs the smoke probe against the migrated API started on the disposable PostgreSQL service.
- Frontend CI validates both frontend copies: the deployed `apps/web/` application gets strict TypeScript checking, production build, preview route smoke checks and unit tests; the canonical root frontend source gets its own dependency install, formatting, lint, strict TypeScript check, build and unit tests.
- Existing frontend tests, backend API tests, migration round-trip, PostgreSQL tenant/RLS tests, backup/restore rehearsal and live API client integration tests remain in the CI pipeline.

## Acceptance boundaries

These checks strengthen automated release evidence; they do not replace:

- Browser E2E with real test identities and MFA.
- Two-tenant and multi-branch negative-access testing.
- Staging provider sandbox/callback reconciliation.
- Physical POS hardware acceptance.
- Isolated backup restore drills and signed UAT.
- Production release approval and rollback evidence.

A CI job that fails before runner allocation is **BLOCKED**, not PASS or FAIL. A test that runs and reports an assertion or runtime error is **FAIL**. No result is considered passing until the corresponding job has executed on the exact commit.

## Safety preserved

- No database schema or migration changes.
- No production database, account, secret, provider endpoint or hosting configuration changes.
- No production deployment or Vercel promotion.
- No changes to login, MFA policy, token claims, privileged identities or bootstrap configuration.
- No weakening of required checks or tenant/RLS boundaries.

## Current verification status

Implementation is committed to the Phase 4 branch. GitHub Actions and Vercel must complete successfully on the resulting pull request before this phase can be marked complete. Hosted-runner allocation and Vercel preview quota have previously blocked validation; these infrastructure failures must not be represented as application test passes.
