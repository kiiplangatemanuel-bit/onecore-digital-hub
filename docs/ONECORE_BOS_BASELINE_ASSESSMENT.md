# OneCore BOS baseline assessment

**Assessment date:** 23 November 2026  
**Repository:** `kiiplangatemanuel-bit/onecore-digital-hub`  
**Assessed ref:** `main`  
**Assessed commit:** `955467aab78c01303e7614cc3e87604332f37da3`  
**Purpose:** Establish a code-backed baseline for evolving OneCore Digital Hub into the OneCore Business Operating System (BOS).

## 1. Executive assessment

The repository already contains a substantial modular-monolith foundation for the BOS direction. A rebuild or second API/database is not recommended.

The existing architecture should be preserved and completed:
- Root `src/` is the canonical frontend source.
- `apps/web/` is the generated/synchronized frontend copy used by the Vercel deployment.
- `apps/api/` is the shared FastAPI backend and domain modular monolith.
- The existing PostgreSQL database and Alembic migrations remain the system of record.
- Render remains the API/worker host; Vercel remains the single frontend host.
- OneCore AI must remain subordinate to the existing API for identity, permissions, approvals, provider access, database transactions and audit.

This assessment is based on source and repository metadata only. It is not a live production, database, Render, Vercel or end-to-end acceptance certification.

## 2. Repository baseline

The assessed main tree contains approximately 1,350 tracked paths and includes:
- Root frontend application, routes, components, tests and styling.
- `apps/api/app/api/` route families for accounting, HR/payroll, inventory, POS, procurement, CRM, healthcare, pharmacy/lab, school, SACCO, property, hotel, restaurant, developer access, platform administration and workflows.
- Shared API core for database access, identity, security, tenancy, authorization, module registry and platform controls.
- Domain services for accounting, reconciliation, inventory, POS, CRM, AI hosting, AI usage policy, provider receipts and workflow notifications.
- Background worker entry points for AI, identity email, CRM scheduling, inventory expiry, webhooks, workflow notifications and escalations.
- 166 Alembic migration files under `apps/api/migrations/versions/`.
- Extensive frontend and backend test files.
- Architecture, operational, release-gate, staging, AI, hardware and industry acceptance documentation.

The root README and `AGENTS.md` explicitly establish one frontend, one API, one production database, a shared identity foundation, role/organization/branch/entitlement-driven navigation and backend-enforced authorization. They also state that the root frontend is the editing source and `apps/web/` is synchronized/generated. Do not hand-edit the generated frontend copy or create a second portal/API/database.

## 3. Existing architecture and positive findings

### Frontend and API
- The frontend uses TanStack Start/Router, React and Vite.
- `src/lib/api.ts` is documented as the shared API client.
- Frontend tests cover admin routes, authentication readiness, tenant context, branch scope, navigation, workspace routes and AI surfaces.
- Frontend CI is configured for dependency installation, formatting checks, lint, production build and tests.

### Backend and data
- The API is FastAPI with SQLAlchemy and Alembic.
- `apps/api/app/core/database.py` centralizes SQLAlchemy engine setup and imports the runtime-role transaction hook.
- `apps/api/app/core/tenancy.py` enforces membership, branch context and subscription/module entitlement checks.
- `apps/api/app/core/authorization.py` centralizes role permissions, module grants and request-path classification.
- Backend tests include authorization, branch-scope RLS, database security, audit immutability, accounting, payroll, inventory concurrency, payment callbacks and AI job processing.

### AI
- The API owns tenant authorization, approval state, provider credentials, database operations and audit.
- `apps/api/app/workers/onecore_ai_agent_worker.py` is an HTTPS polling worker with a service token and no database credential usage in its implementation.
- AI agent execution is explicitly disabled in the production Blueprint by default pending acceptance and rollout approval.
- Keep the AI worker internal to the existing OneCore Render project and do not provision a second API or give the worker production database credentials.

### Staging and release governance
- `render.staging.yaml` defines isolated staging API and PostgreSQL resources.
- `docs/STAGING_ENVIRONMENT.md` specifies separate restricted runtime roles and no reuse of production credentials.
- `docs/PLATFORM_STABILITY_RELEASE_GATES.md` prohibits production migrations, destructive changes, hosting topology replacement and production promotion until the relevant gate has evidence.

## 4. P0 findings and blockers

### P0.1 — Alembic head assertion is stale
The current migration chain contains migrations `0142` through `0145` after merge revision `0141_merge_inventory_landed_costs_head`. The current test `apps/api/tests/test_alembic_revision_heads.py` still asserts that the only Alembic head is `0141_merge_inventory_landed_costs_head`.

Migration `0145_global_organization_knowledge.py` revises `0144_knowledge_root_superadmin_audience_rls.py`, which revises `0143`, then `0142`, then `0141`. Therefore the test's expected head does not match the current source migration chain and is expected to fail unless another test setup deliberately excludes these migrations. Correct the test to assert the actual current single head and validate its parent chain. Then run Alembic heads/history and a clean PostgreSQL upgrade in disposable CI/staging. Do not run migrations against production as part of this correction.

### P0.2 — CI runner allocation remains unresolved in recorded evidence
Open repository issue #249 records that frontend and backend GitHub Actions jobs previously failed before executable steps were created, with empty step lists and unavailable job logs. The workflows contain real lint, build, migration and test commands; do not weaken or replace them.

For the assessed main commit, the available combined commit status returned a successful Vercel status, while the GitHub connector returned no associated PR-triggered workflow runs. This does not establish that frontend/backend GitHub Actions passed. Re-establish visible GitHub Actions execution and retain the resulting step outcomes as release evidence.

### P0.3 — Production readiness remains unproven
`docs/QA_CURRENT_RELEASE_STATUS.md` is dated 17 November 2026 and explicitly records 0 accepted out of 75 tracked categories at that audit, with production promotion blocked. It lists specialist UAT, tenant/branch negative tests, provider sandbox verification, PostgreSQL concurrency, migration/restore rehearsal, hardware acceptance and AI worker execution as outstanding evidence.

The 17 November status must be refreshed against the current main commit and actual current infrastructure before being treated as a current production report.

### P0.4 — Background worker and infrastructure state needs live confirmation
The repository contains worker code and Render Blueprint declarations, but source declarations alone do not prove that Render resources are provisioned, healthy or continuously consuming jobs. The 18 November stability report records missing/uncertain AI and email worker runtime provisioning, Free API cold-start risk, staging infrastructure/cost approval requirements and Vercel preview quota constraints. These observations are dated and require fresh read-only inspection before action.

Do not create duplicate workers or change paid plans without explicit cost approval.

### P0.5 — Authentication and notice changes require deployed verification
The latest main includes merged PR #416, which removes the maintenance-notice UI while preserving backend notice records/APIs, and merged PR #417, which adjusts registration plan display/catalogue deduplication. These are source-level facts, not proof that the deployed site reflects them or that login/registration works end-to-end.

Verify public, organization and administrator sign-in separately against the deployed API, and verify the current frontend deployment commit before declaring the recent UI issues resolved.

## 5. Architecture decisions for OneCore BOS

1. Preserve the modular monolith. Do not split business domains into separately deployed APIs without measured need.
2. Keep one canonical frontend and one shared API.
3. Keep one identity/session/MFA and authorization model.
4. Treat organization, branch, role, permission and subscription entitlement as server-validated context.
5. Keep financial ledger, payment lifecycle, reconciliation and audit shared across modules.
6. Use common workflow, notification, document, integration and reporting services.
7. Make module-to-module flows explicit through stable service contracts/events, idempotency and audit records.
8. Keep AI as a controlled assistant; sensitive operations require human approval and API-side revalidation.
9. Preserve the existing staging/prod separation and do not use production as a test environment.
10. Preserve the root frontend/canonical frontend source-of-truth and generated `apps/web/` synchronization rules.

## 6. Recommended execution order

### P0 — Establish a trustworthy baseline
- Fix the stale Alembic head assertion.
- Restore visible GitHub Actions execution without weakening checks.
- Refresh release status against current main.
- Verify current frontend and API deployment commit/version.
- Read-only inspect Render services and worker health.
- Verify administrator and organization authentication.
- Verify maintenance notice UI removal and registration plan flow.
- Confirm staging database isolation and restore rehearsal.

### P1 — Complete shared platform services
- Identity, organization, branch and granular authorization.
- Workflow maker-checker, quorum/parallel approvals and escalation.
- Durable notifications with provider receipts and retries.
- Document access, versioning, malware scanning and restore.
- Integration registry, webhook verification and reconciliation.
- Append-only audit and operational monitoring.

### P2 — Validate integrated business lifecycles
- Procurement to goods receipt, accounts payable and payment reconciliation.
- POS to stock movement, payment confirmation and accounting.
- Payroll to payslip, payment batch and ledger.
- Sales to invoice, receivables and settlement.
- Industry workflows to shared finance and audit.

### P3 — Controlled AI and enterprise operations
- Provision/verify the internal AI worker only after cost approval and staging acceptance.
- Verify approval binding, tenant/branch scope, retries, idempotency and audit.
- Validate hardware, card-terminal and provider-specific integrations in their sandboxes.
- Complete recovery, performance and security acceptance.

## 7. Mandatory evidence before calling a module complete

Each module must demonstrate:
- Frontend route and user workflow.
- Real API integration (no mock/demo fallback).
- Database persistence and transaction integrity.
- Server-side authorization and tenant/branch isolation.
- Audit history.
- Error handling, retry and recovery behavior.
- Automated unit/API/integration tests.
- Cross-module lifecycle and reconciliation tests where applicable.
- Staging user acceptance.
- Deployment/version evidence.

## 8. Safety boundary

This assessment authorizes repository inspection and documentation only. It does not authorize production database writes or migrations, secret changes, paid infrastructure provisioning, Render/Vercel configuration changes, deployment promotion, force-pushes, or merging unrelated feature PRs.

**Assessment conclusion:** OneCore already has the right high-level BOS direction in its source architecture. The immediate priority is not adding another architectural layer; it is restoring reliable CI evidence, correcting the migration-head test, refreshing the release baseline and proving the existing shared services and business lifecycles in isolated staging.
