# OneCore platform stability programme

**Status:** Baseline inspection started — 17 November 2026  
**Scope:** Entire OneCore Digital Hub monorepo  
**Release rule:** No production database migration, destructive data change, Render topology replacement, or Vercel production promotion is permitted until the relevant gate below has passed and evidence is attached.

## 1. Preserve the current production topology

- Keep the existing Render web service `onecore-digital-hub` (service ID `srv-dbrpmpei0phs73b431c0`) as the canonical API.
- Keep the existing Vercel project `onecore-digital-hub` as the single frontend.
- Keep the existing production database and its current connection configuration unchanged during stabilisation.
- Keep AI execution as a worker in the same Render project, calling the existing API; do not create a second API service or a second database.
- Do not copy production secrets into source control, CI output, preview deployments, or this document.

## 2. Baseline evidence and blockers

### Confirmed healthy signals

- Render API service is not suspended and is configured with health check path `/ready`.
- Render reports the deployment for main commit `1020fc283df4d07a485a3ebcda0bd10e81422510` as live; its build and deploy events succeeded.
- Render application logs repeatedly recorded `GET /ready` responses with HTTP 200 after that deployment.
- Vercel has a READY production deployment for the same main commit, with target `production`.
- The API Dockerfile imports the FastAPI application at image-build time, checks the Alembic graph, runs as a non-root user, and configures a container health check.

### Release blockers requiring resolution

1. **Alembic migration collision:** open PRs #149, #150 and #151 each add a different revision named `0098`. These revisions must be reconciled into one linear, reviewed migration chain (or a deliberate merge revision) before any of them is merged or deployed. Re-check `alembic heads`, upgrade, downgrade and re-upgrade against disposable PostgreSQL.
2. **GitHub Actions execution:** the latest inspected frontend and backend runs for those PR heads failed with no steps recorded and no downloadable job logs. Treat this as an unresolved CI execution/infrastructure failure, not as passing tests and not as proof of a source-code failure. Restore a usable runner/log trail, then rerun the complete suite.
3. **AI worker topology:** the Render workspace service inventory returned the API and identity-email worker, but did not return a service named `onecore-ai-agent-worker`, even though `render.yaml` declares that worker. Verify whether it is intentionally absent, suspended, or not yet provisioned. Do not create a duplicate or alter the API/worker credentials as part of this baseline check.
4. **Vercel production vs preview:** distinguish READY preview deployments from the READY production deployment. Only a deployment with target `production` is production evidence.

## 3. Execution sequence

### Gate A — Stabilise build and release controls

- Restore GitHub Actions job execution and retained logs.
- Run frontend install, lint, tests, type checking (where configured), route generation and production build.
- Run backend dependency install, Python compilation, full pytest, PostgreSQL migration upgrade, downgrade/re-upgrade, single-head assertion and tenant/branch isolation tests.
- Run live API client integration tests against an ephemeral migrated PostgreSQL-backed API.
- Require CI checks to pass before Render auto-deploy or Vercel production promotion.

### Gate B — Authentication and rendering

- Test public pages, customer login, organisation selection, organisation dashboard, Superadmin login/dashboard, MFA enrollment/challenge/replay rejection, authenticated support, notification centre, and logout/session revocation.
- Include server rendering and browser navigation/refresh tests for privileged and tenant workspaces.
- Assert that a rendering failure shows a usable error boundary and does not white-screen the shared shell.

### Gate C — API, database and tenancy

- Verify `/health` liveness separately from `/ready` database and RLS readiness.
- Verify production runtime role is least-privileged and `NOBYPASSRLS`; check FORCE RLS and branch policies.
- Test two organisations with multiple branches and representative roles. Attempt cross-tenant and cross-branch reads, writes, exports and background jobs; all unauthorized access must be rejected.
- Verify audit history append-only protections and privileged exception auditing.
- Never run migration or restore rehearsals against the production database.

### Gate D — Render and worker operations

- Confirm the existing API remains the only API service and retains `/ready` health checks.
- Verify AI worker service identity, same Render project, API URL, token linkage, worker heartbeat, claim/ack/retry behaviour, graceful shutdown and approval-only execution.
- Verify email worker and other required workers independently; worker failure must not crash the API process.
- Check startup logs, crash/restart events, resource metrics and request error rates.

### Gate E — Vercel and end-to-end customer workflows

- Verify the existing Vercel project, production aliases, API base URL, CORS and redirect allowlists.
- Test sign-in, role-based navigation, module access, support, notifications and real frontend-to-API calls.
- Run browser smoke tests against a preview deployment before production promotion.
- Do not treat a READY preview deployment as proof of production rollout.

### Gate F — Recovery and production acceptance

- Rehearse PostgreSQL backup, checksum verification and restore into a disposable database.
- Verify backup retention, point-in-time recovery configuration, file/object-storage recovery and documented rollback.
- Run security, dependency, load and accessibility checks.
- Obtain organisation-level UAT and retain the exact frontend/API commits, migration head, test reports, deployment IDs, health evidence and rollback decision.

## 4. Required release evidence

A release is not complete until all of the following are attached to the release record:

- GitHub Actions run URLs with successful frontend and backend jobs and downloadable logs.
- Exactly one Alembic head and successful PostgreSQL upgrade/downgrade/re-upgrade evidence.
- Tenant/branch isolation, MFA, audit immutability and critical workflow test results.
- Render API and worker service IDs, live deploy IDs, startup logs, worker heartbeat and `/ready` HTTP 200 evidence.
- Vercel production deployment ID and target `production`, plus browser smoke-test results.
- Backup verification and isolated restore evidence.
- Explicit production approval and rollback owner.

## 5. Change safety

- No production secrets are to be requested, printed, committed or rotated as part of this programme without a separately approved change.
- No production migration is to be run by an individual feature PR.
- Keep the API, AI worker, frontend and database in their existing hosting/project boundaries.
- Any new worker or service must be verified against the Render inventory first to avoid duplicates.
- If a gate fails, stop promotion, retain logs and rollback evidence, and fix the failing gate before continuing.
