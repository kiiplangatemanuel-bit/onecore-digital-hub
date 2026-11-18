# OneCore platform stability programme

**Status:** Baseline inspection updated — 18 November 2026  
**Scope:** Entire OneCore Digital Hub monorepo  
**Release rule:** No production database migration, destructive data change, Render topology replacement, or Vercel production promotion is permitted until the relevant gate below has passed and evidence is attached.

## 1. Preserve the current production topology

- Keep the existing Render web service `onecore-digital-hub` (service ID `srv-dbrpmpei0phs73b431c0`) as the canonical API.
- Keep the existing Vercel project `onecore-digital-hub` as the single frontend.
- Keep the existing production Supabase database and its current connection configuration unchanged during stabilisation.
- Keep OneCore AI as an internal worker in the same Render project, calling the existing API over authenticated HTTPS; do not create a second API service or a second production database.
- Do not copy production secrets into source control, CI output, preview deployments, or this document.

## 2. Current baseline evidence and blockers

### Confirmed healthy signals

- Render API deployment `dep-dbubtfq39q4c738e6h60` is live on main commit `eae525da00fde84661916afed6ecc9b4a50d6db4`.
- Vercel production deployment `dpl_BeLoGoFNJWnmNwVgkjQKL5vU8TTe` is READY on the same commit and has target `production`.
- The latest observed Render API `/ready` requests returned HTTP 200 after the deployment.
- Production Supabase Alembic revision is `0099_merge_current_feature_heads`.
- Production catalog inspection found 197 public tables with both RLS enabled and FORCE RLS enabled; no public table without RLS or without forced RLS was found.
- `audit_events` has its account-global INSERT policy and its immutable trigger is enabled for normal application sessions (`tgenabled='O'`).
- The API Dockerfile imports the FastAPI application at image-build time, checks the Alembic graph, runs as a non-root user, and configures a container health check.

### Release blockers requiring resolution

1. **MFA audit RLS failure:** Render logs recorded `POST /api/v1/auth/mfa/challenge` returning HTTP 500 for invalid MFA codes because the account-global failed-attempt audit INSERT lacked the transaction-local verified user context required by the existing `audit_event_insert` policy. PR #159 rebinds the verified user immediately before the audit write, explicitly writes `organization_id=NULL`, adds readiness checks and regression coverage. It is not merged or deployed; CI and isolated PostgreSQL validation remain required.
2. **GitHub Actions runner allocation:** Backend and frontend workflow jobs repeatedly fail before recording any steps. Latest retries still return no steps or downloadable logs. Standard `ubuntu-latest` workflow configuration is present; this remains an external Actions runner/availability issue, not a demonstrated source test failure.
3. **Audit SECURITY DEFINER grants:** Supabase security advisors report that `public.onecore_guard_audit_event_mutation()` and `public.onecore_is_root_superadmin()` are executable by `anon` and `authenticated`. PR #163 adds Alembic revision `0100_restrict_audit_definer_execution` to revoke browser-role execution and retain only the API predicate grant. It is not merged or applied.
4. **AI worker not provisioned:** Render inventory contains the API and identity-email service but no `onecore-ai-agent-worker`, although the Blueprint declares it. PR #161 aligns the worker code, Blueprints and documentation with HTTPS-only API polling and no database/provider/signing credentials. It is not merged or deployed; a paid worker is required.
5. **Identity-email worker is not continuously available:** The live `onecore-identity-email-worker` is a free `web_service`, not a Render background-worker resource. Its background consumer thread started at 20:54 UTC and shut down at 21:09 UTC. Free web services spin down after 15 minutes without inbound traffic, so this process cannot be treated as a continuously running production queue worker.
6. **API cold-start availability:** The canonical API service is also on Render's Free plan. Free web services spin down after 15 minutes without inbound traffic and can take about one minute to start on the next request. This is a confirmed availability risk for sign-in and other first requests after idle periods. An always-on paid service requires cost approval; no plan upgrade was made.
7. **Staging infrastructure absent from connected accounts:** No Render Postgres instance and no Supabase database branch were found. Production migrations and RLS behavior must not be used as a substitute for isolated staging. Provisioning staging requires approval of any non-zero infrastructure cost.
8. **Worker Blueprint mismatch:** The live identity-email resource is a free web service, while `render.yaml` declares a paid background worker under a different name. PR #160 was closed because a name-only edit would not resolve the service-type mismatch or the idle spin-down behavior. Do not sync/adopt until the intended paid worker migration is reviewed.
9. **Database performance debt:** Supabase advisors report 273 unindexed foreign keys, 275 RLS init-plan warnings, 100 multiple-permissive-policy warnings, five duplicate unique indexes and 434 unused-index notices. These require schema-by-schema review and isolated performance testing; do not bulk-drop or bulk-create indexes against production.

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
- Verify audit history append-only protections, restricted SECURITY DEFINER execution and privileged exception auditing.
- Never run migration or restore rehearsals against the production database.

### Gate D — Render and worker operations

- Confirm the existing API remains the only API service and retains `/ready` health checks.
- Upgrade the API to an always-on plan before treating it as production-available.
- Provision/verify paid background workers in the same Render project; check API URL, token linkage, worker heartbeat, claim/ack/retry behaviour, graceful shutdown and approval-only execution.
- Verify email worker and other required workers independently; worker failure must not crash the API process.
- Check startup logs, crash/restart events, resource metrics and request error rates.

### Gate E — Vercel and end-to-end customer workflows

- Verify the existing Vercel project, production aliases, API base URL, CORS and redirect allowlists.
- Test sign-in, role-based navigation, module access, support, notifications and real frontend-to-API calls.
- Run browser smoke tests against a preview deployment before production promotion.
- Do not treat a READY preview deployment as proof of production rollout.

### Gate F — Recovery and production acceptance

- Provision an isolated staging database and backend before applying new migrations.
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
