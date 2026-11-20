# Superadmin Control Centre — implementation tracker

Baseline: OneCore Complete Ecosystem and Workflow Master Specification UPDATED (3), categories 26 and 62, section 7.1, and the 75-category implementation definition of done.

This is an evidence register. A screen, route, module folder, or placeholder is not completion. A capability is Complete only when database/configuration, backend, frontend, permissions, validation, tests, monitoring, documentation, and deployment evidence have been reviewed.

## Non-negotiable authentication protection
- Preserve the existing /admin/login route and its canonical LoginForm adminMode password + MFA flow.
- Preserve the existing Root Superadmin identity, role, MFA factors, recovery codes, active sessions and authentication policy.
- Keep mandatory MFA for every privileged platform role.
- Do not change the login route, login form, MFA challenge, token claims, session assurance, bootstrap account or production auth configuration during feature work unless a separately reviewed auth-only change is required.
- Every Superadmin feature must be protected by server-side role authorization; frontend navigation is not an access control.
- No public registration flow may assign a platform role.
- Do not grant unrestricted access to confidential tenant/customer records or private files.

## Repository audit at baseline main
Commit audited: 9e0c3d3c988f98f14d5455bf87a34032c60d7665.

### Existing functional foundation (partial; not full category completion)

| Capability | Evidence found | Status / gap |
|---|---|---|
| Superadmin login | apps/web/src/routes/admin.login.tsx uses LoginForm adminMode; shared login.tsx handles MFA challenge and administrator identity check | Preserve; regression tests required |
| MFA and privileged session enforcement | apps/api/app/core/security.py; apps/api/tests/test_mfa.py; privileged-role MFA policy | Existing foundation; production enrollment/configuration and regression evidence must remain verified |
| Platform dashboard | GET /api/v1/admin/platform/overview; apps/web/src/routes/superadmin.tsx | Partial: basic counts only; no full operational health, revenue, adoption, incident and approval aggregation |
| Users and organizations | list/search/filter and activate/suspend; root-only tenant provisioning with initial owner or one-time invitation; invitation list/create/revoke; branch list/create/deactivate/reactivate; audited all-session invalidation by auth-version | Partial: secure email delivery/retry, full account verification lifecycle, interactive browser E2E and production-like UAT remain |
| Platform roles | role catalogue, mandatory MFA, persisted per-user grant/revoke overrides, root-only assignment, audit and auth-version invalidation; role changes clear role-contextual overrides | Partial: full API-wide authorization matrix and regression evidence remain required |
| Subscriptions and plans | plans, subscriptions, pending payment review and related UI/API | Partial: full licensing, renewals, trials, grace periods, usage metering, refunds and commercial exceptions need end-to-end evidence |
| Notices | draft and second-person publication workflow | Partial: targeted scheduling, localization, withdrawal/expiry, delivery analytics and complete channel delivery need verification |
| Audit | platform audit list and audit writes for current admin mutations | Partial: tamper-evidence, retention, export, before/after detail, access controls and broader event coverage need verification |
| Custom domains and notices | domain and notice models/routes exist elsewhere in platform APIs | Partial: complete Superadmin review/activation/SSL lifecycle and target/approval UI need verification |
| Tenant/branch controls | Superadmin organization-scoped branch and invitation APIs; PostgreSQL catalog confirms forced RLS on 57 branch-owned tables and tenant policies on identity/tenant tables | Partial/blocker: production Alembic is 0073, so migration 0076 branch-scope restrictive policy is absent on all 57 branch-owned tables; run behavioral PostgreSQL tests and deploy reviewed migrations before production acceptance |

### Section 1 implementation increment (PR #77)
- Added Root Superadmin tenant provisioning, initial owner assignment/invitation and optional initial branch.
- Added organization-scoped Superadmin branch and invitation lifecycle APIs and UI.
- Added reasoned platform-wide session invalidation for non-root accounts using auth-version checks; retained owner-only session-table RLS with no admin bypass.
- Added stale-session indication in the account-owned device inventory.
- Added regression tests for provisioning, invitation token hashing/scoping, branch lifecycle, session invalidation and route registration.
- Production account lookup confirmed the configured Root Superadmin identity is active and its MFA factor is enabled; no credentials or authentication configuration were changed.
- Production database remains at Alembic revision 0073_subscription_price_snapshot. PostgreSQL catalog inspection found ENABLE/FORCE RLS on the 57 tables carrying branch_id, but **0 of 57** have the restrictive `onecore_branch_scope_restrictive` policy because migration 0076 is not deployed. The user_sessions table remains owner-only. Current-commit backend/frontend CI jobs failed before any job step/log was produced, so no tests ran. Do not mark Section 1 Complete until CI executes successfully, branch-scope migration is applied through an approved production migration window, and login/MFA regression tests pass.

### Explicitly incomplete or not yet evidenced as end-to-end Superadmin workflows
- Product and module catalogue, lifecycle, dependencies, versions and tenant entitlements.
- Global settings, feature flags, staged rollout and rollback.
- Integration/provider registry, credential references/rotation, sandbox approval, callback health and reconciliation.
- Central CMS, media library, multilingual review, SEO and scheduled publishing.
- Notification centre with channel templates, audience targeting, delivery tracking and retries.
- Privacy-preserving platform analytics and scheduled executive reports.
- Maintenance scheduling, scoped restrictions, approval, offline POS protection, recovery and reports.
- Incident command, severity, assignments, timeline, evidence, communications and post-incident actions.
- Public status publication and subscriptions.
- Release approvals, staged rollout, migration/rollback evidence and adoption.
- Service directory, dependencies, ownership and lifecycle.
- Backup schedules, integrity verification, isolated restore, PITR/DR and RTO/RPO evidence.
- Operational observability for APIs, database, workers, queues, integrations and alerts.
- Customer onboarding/adoption, migration, training and go-live readiness.
- Developer and partner verification, teams, agreements, scopes, quotas, API credentials and marketplace approvals.
- Support administration, SLA, assignment, escalation and performance.
- Careers/recruitment administration and candidate lifecycle.
- Community moderation, documentation governance, secure files, events and digital marketing.
- Enterprise governance, data rights, privacy requests, access reviews, segregation of duties and dual authorization.
- Internal OneCore company administration, cross-product BI and Superadmin workflow/automation administration.
- Emergency controls with scoped impact, reason, confirmation, configured dual approval and immutable audit evidence.

## Required Superadmin navigation groups
1. Dashboard
2. Identity & Access
3. Organizations & Tenants
4. Products & Modules
5. Subscriptions & Finance
6. Integrations & APIs
7. Digital Ecosystem
8. Communications
9. Analytics & Audit
10. Security & Compliance
11. Operations Centre
12. Global Configuration

Expose each group only where the signed-in role has the corresponding backend permission. Each group must resolve to working screens backed by real APIs and persisted records. Hide unavailable actions, but enforce permissions again on the server.

## Delivery sequence and acceptance gates
1. Protect and regression-test existing Superadmin login, MFA, /admin redirect, role checks and session revocation. No login changes during ordinary feature increments.
2. Complete dashboard, identity, platform role/permission matrix, tenant lifecycle and tenant-safe metadata inspection.
3. Complete products/modules, entitlements, subscriptions, billing, licensing and payment reconciliation.
4. Complete integrations/API governance, security/privacy, audit and compliance.
5. Complete CMS, media, multilingual content, notifications, analytics, developer, partner, support, careers, community, docs, files and events administration.
6. Complete maintenance, incidents, status, releases, service directory, observability, backup/restore and disaster recovery.
7. Complete onboarding, BI, internal OneCore operations, workflow/automation and emergency controls.
8. Run PostgreSQL migration checks, backend unit/integration/security tests, frontend lint/build/tests, browser E2E, tenant/branch negative tests, backup restore, UAT and production smoke tests.

## Acceptance evidence required for every increment
- Schema/migration and constraints where data is introduced.
- Backend API contracts, validation, idempotency and authorization.
- Responsive frontend loading, empty, error and success states.
- Positive and negative role tests, including cross-tenant and cross-branch denial.
- Audit and approval evidence for privileged/high-impact mutations.
- Unit, integration, security and end-to-end test results.
- Monitoring, deployment configuration, backup/restore and rollback evidence.
- User/operator documentation and UAT sign-off.

## Known UI authorization issue to address
The current Superadmin UI defines no support tab, but its role visibility branch attempts to filter for support. That produces an empty navigation for support_admin. Add a real Support administration area only together with its server-side APIs and scoped authorization; do not expose a non-functional tab.

## Current release rule
Do not merge a Superadmin increment or call it production-ready while required CI checks are failing, test execution is unverified, a migration is unsafe, or the Superadmin login/MFA regression suite is not green. Do not merge/deploy to production without the required review and approval.

## Dedicated integration registry increment

A governed provider catalogue and tenant integration-management increment is scoped in [INTEGRATION_REGISTRY_IMPLEMENTATION_INCREMENT.md](./INTEGRATION_REGISTRY_IMPLEMENTATION_INCREMENT.md). Current state remains partial: the Superadmin endpoint is environment-readiness metadata for a limited provider list, and Organization Admin uses generic platform-programme records rather than a dedicated assigned-provider registry. The increment requires normalized additive schema, explicit RLS and tenant/branch API authorization, secret-reference-only storage, provider-specific verification evidence, Superadmin assignment/certification workflows, and an Organization Admin integration workspace. No production migration or rollout is permitted until the documented disposable-PostgreSQL, RLS, migration, backup/restore, auth/MFA regression and end-to-end gates pass.
