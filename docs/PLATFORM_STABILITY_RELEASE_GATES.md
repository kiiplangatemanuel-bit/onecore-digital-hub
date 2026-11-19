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

- The existing Render API service remains the canonical backend. Its latest inspected deployment built and deployed successfully from main commit `4fd254097e64602956746364ced5e2b8b02f81c1` at 19:42 UTC on 18 November 2026.
- Render logs sampled from 19:42–20:35 UTC show repeated `GET /ready` HTTP 200 responses, no application error/fatal records and no 5xx request records. This is a bounded log sample, not a full end-to-end acceptance test.
- Historical 18 November baseline: production Supabase Alembic revision was `0105_pos_peripheral_delivery_retry_lease`. The 19 November read-only inspection below supersedes that value and records the current revision as `0130_public_support_audit_rls`.
- Production catalog inspection found 203 public base tables, all with RLS enabled and FORCE RLS enabled.
- The production `audit_event_insert` policy is present. The immutable audit trigger and its SECURITY DEFINER functions have been retained; live ACL inspection confirms the audit trigger function is not executable by `anon` or `authenticated`, and `onecore_is_root_superadmin()` is executable by `onecore_api` but not by browser roles.
- PR #159 (MFA audit RLS context) and PR #163 (audit SECURITY DEFINER grants) are merged. Their earlier “not merged” status in this document was stale.
- PR #161 (API-only AI worker boundary) is merged. The code and Blueprint are present, but a live worker resource is still absent.
- The production API remains on Render Free. No production database migration, database write or hosting plan change was made during this audit.

### Release blockers requiring resolution

1. **GitHub Actions runner allocation:** The latest inspected frontend and backend workflow jobs failed before recording executable steps. The current workflows already contain the failure-propagation diagnostic fix from merged PR #221. This remains an external Actions runner/availability issue, not a demonstrated application test failure. Do not weaken required checks or repeatedly retry without a changed runner condition.
2. **AI worker not provisioned:** PR #161 is merged and `render.yaml` declares `onecore-ai-agent-worker`, but the live Render inventory contains only the API and identity-email services. The API log explicitly reports “Embedded AI worker disabled; dedicated worker service owns the queue”. Approved AI jobs therefore have no verified external consumer. The worker is configured for the same Render project, authenticated HTTPS API polling and no direct database credentials. Provisioning the declared Starter background worker incurs cost and requires approval.
3. **Identity-email worker service mismatch:** The live `onecore-identity-email-worker` is a Free `web_service`, while `render.yaml` declares it as a paid background worker. Its logs show the process started at 19:46:14 UTC and shut down cleanly at 19:56:19 UTC. Continuous queue consumption is not established. Correcting the resource type/plan requires a controlled paid-worker change; do not create a duplicate worker or silently change the existing resource.
4. **API cold-start availability:** The canonical API is also on Render Free. This is a known availability risk for sign-in and other first requests after idle periods. An always-on API plan requires cost approval; no plan upgrade was made.
5. **Isolated staging infrastructure absent:** No Render PostgreSQL instance and no Supabase development branch were present in the connected account inventory. Do not use production as a staging substitute. Provisioning an isolated database and backend may incur cost and requires approval.
6. **Vercel preview quota:** Vercel explicitly rejected a recent preview deployment after the Free-plan limit of more than 100 deployments in 24 hours was reached. Avoid repeated preview triggers until the quota window resets or deployment capacity is increased. The existing production project and aliases were not changed.
7. **Historical public-support audit failure:** Render recorded `POST /api/v1/support/public/tickets` returning HTTP 500 at 18:39:21 UTC with `psycopg.errors.InsufficientPrivilege` on `audit_events`. The current database policy includes the guest-token audit branch, and the latest sampled post-deploy window contained no application errors; however, no public ticket submission was observed after that deployment. Treat the guest support workflow as awaiting an isolated PostgreSQL regression test and staging acceptance, not as verified fixed.
8. **Database performance debt:** Supabase performance advisors still report multiple index and RLS-policy optimisation findings, including unindexed foreign keys, RLS init-plan and permissive-policy warnings, duplicate indexes and unused-index notices. Review each finding against query plans and workload on staging. Do not bulk-create or bulk-drop indexes on production.
9. **AI provider configuration:** The production Blueprint keeps `INTEGRATION_AI_ENABLED=false`, and primary/fallback/tertiary provider credentials are declared as unsupplied secret variables. AI chat cannot be considered live until the provider endpoint, API key and model are configured and tested. Agent execution remains disabled pending staging acceptance and explicit rollout approval.

### Current open implementation PRs

- PR #290 — corrects a stale OneCore AI worker route test; draft, mergeable, CI execution blocked by runner availability.
- PR #291 — isolates public OneCore AI requests from private session context and reconciles the root frontend source with the deployed mirror; draft and mergeable, but its latest Vercel preview attempts were blocked by the Free-plan daily deployment quota. Automated test execution remains blocked.
- PR #292 — updates this architecture guide and operational baseline; draft, mergeable, documentation-only.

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

## 2026-11-19 read-only acceptance inspection

- The connected production database is at Alembic revision `0130_public_support_audit_rls`. No Supabase development branch is available, so production must not be used as a substitute for isolated migration testing.
- The `onecore_api` database role is `NOBYPASSRLS`. RLS and FORCE RLS are enabled on `support_ticket_verifications`, `support_ticket_events`, and `support_notifications`; however, production privilege metadata shows that `onecore_api` lacks the table privileges needed by the support API and SLA worker. Render logs show repeated `permission denied for table support_ticket_verifications` failures after the 0130 deploy. PR #334 adds migration `0131_support_api_grants` with narrow grants; it is not applied and requires staging acceptance first.
- The Render workspace inventory contains the existing OneCore API and identity-email service but no provisioned `onecore-ai-agent-worker`. The identity-email service is a Free web service, not a dedicated always-on background worker. Do not create or upgrade paid resources without approval.
- The latest frontend and backend GitHub Actions jobs failed before any steps executed. The Vercel preview check is blocked by the project's daily build quota. These are infrastructure/runner failures, not test passes.
- Organization-admin query caches for integrations, billing, departments, notices, role permissions and member overrides must remain keyed by the active organization ID to prevent stale cross-tenant display after switching organizations.
- No production data, schema, credentials, deployment, provider transaction or external integration was changed or fabricated during this inspection.


### Organization MFA policy implementation

- Organization MFA is an opt-in tenant policy stored on the organization record and defaults to disabled for existing tenants.
- Organization Admin can change the setting through the existing organization profile/settings API. The endpoint remains protected by active organization membership and the `org_admin` role, and changes are recorded in organization audit history.
- Because OneCore accounts can belong to multiple organizations, an active MFA requirement in any organization membership applies to that account until the user leaves that organization or its administrator disables the requirement.
- Customer sign-in checks active memberships for an organization requiring MFA. Members without an enrolled factor receive the existing restricted MFA-enrollment token; members with an enabled factor receive the existing single-use MFA challenge. The shared authenticated-user resolver also rejects non-MFA sessions as soon as any active membership requires MFA, so the policy is not limited to future logins.
- The existing platform-role MFA check and administrator login audience restrictions remain unchanged. No Superadmin MFA enrollment, challenge, recovery, or disable endpoint is changed by this feature.
- Turning the organization requirement off does not remove users' personally enrolled MFA factors. It removes only the organization-level requirement; users who independently enabled MFA continue to use it.
- Enabling the setting immediately blocks existing non-MFA authenticated sessions on their next API request; members must sign in again and enroll or verify MFA. Disabling the setting removes only the organization requirement; individually enabled MFA factors and Superadmin MFA remain enforced.
- Required acceptance: verify default-off legacy login, enabled-policy enrollment, enabled-factor challenge, disabled-policy password login, tenant-boundary denial, and unchanged Superadmin MFA tests before release.

## 2026-11-19 organization MFA boundary

- Organization MFA is an organization-level opt-in policy stored as `organizations.mfa_required`; migration `0132_organization_mfa_policy` defaults existing organizations to `false`.
- Only the active `org_admin` membership may change the selected organization's setting through `/api/v1/workspace/organization`. The API records changes in the organization's audit history.
- Login and subsequent API requests enforce the policy for active memberships. Disabling the policy removes the organization-level requirement for existing unverified sessions; a user's separately enrolled personal MFA factor remains their own security choice.
- A requirement in any active organization membership applies to the shared user account because login is account-wide. The Organization Admin UI discloses this behavior.
- Platform administrator identities are explicitly excluded from tenant-policy evaluation. Their existing privileged MFA requirement remains controlled by `platform_role_requires_mfa`; do not modify the Superadmin login or MFA lifecycle as part of organization MFA work.
- Regression coverage includes organization enable/disable, non-admin denial, tenant scoping, enrollment/challenge flow, immediate release of existing non-MFA sessions after policy disablement, and platform administrator MFA enforcement.
- These source-level changes are not accepted until migrations `0131` and `0132` are applied and tested in isolated staging, and the backend/frontend CI jobs execute and pass. Neither migration has been applied to production.
