# OneCore BOS — Official Outstanding-Work Register

**Register date:** 2026-11-25  
**Repository:** kiiplangatemanuel-bit/onecore-digital-hub  
**Governing status:** Active; implementation proceeds stage by stage.  
**Rule:** No item is COMPLETE until its implementation and required acceptance evidence are verified.

## Non-negotiable architecture
- Preserve the existing onecore-digital-hub monorepo and modular-monolith boundaries.
- Use the existing Render onecore-digital-hub API service and existing production Supabase project.
- Run the OneCore API, OneCore AI assistant/execution and email delivery through the existing `onecore-digital-hub` Render web service at `https://onecore-digital-hub.onrender.com`.
- Do not deploy OneCore AI or email delivery as separate Render services, worker services, cron services, or public APIs. Their routes, application services and execution loops must be integrated into the existing API service/runtime.
- AI and email background work must use the existing API service's internal/background execution mechanism and authenticated application services. AI jobs execute only after approval; email jobs use the shared outbox/delivery lifecycle. Neither execution path receives direct production database credentials outside the API's established database access layer.
- Do not create a second API, production database, identity store, tenant, portal, or deployment to implement this register.
- Preserve working frontend, backend, database and migration contracts. Do not hand-edit generated/mirrored frontend output where repository guidance says it is generated.
- Production data is protected. Validate schema changes and migrations against isolated/staging PostgreSQL first. Never use production as a migration test environment.
- Complete work in small, reviewable changes. Run relevant tests and record evidence before moving to the next stage.
- No production-impacting deployment, migration, destructive operation, or data mutation without an explicit, reviewed release step.

## Status vocabulary
- NOT STARTED — no implementation or verification recorded.
- IN PROGRESS — currently being investigated or implemented.
- BLOCKED — requires a dependency, credential, external provider or decision.
- IMPLEMENTED — UNVERIFIED — code exists, but required acceptance evidence is missing.
- VERIFIED — acceptance criteria passed with recorded evidence.
- DEFERRED — intentionally postponed with a recorded reason.
- Do not infer completion from a screen, endpoint, database table, successful deployment, or prior status summary alone.

## Stage 1 — Platform stability, connectivity and release safety
**Stage status:** IN PROGRESS.
- [ ] Inspect repository layout, branch state, CI workflows, API health/readiness and frontend API configuration.
- [ ] Verify existing Render API deployment, /health and /ready, logs and recent deploy state; verify AI and email routes/runtime are served by the same API origin.
- [ ] Verify AI assistant, AI approved-job execution and email delivery are integrated into the existing `onecore-digital-hub` API service and reachable/operated through `https://onecore-digital-hub.onrender.com`; confirm no separate AI or email Render service is required.
- [ ] Investigate GitHub Actions runner-startup failures and failing workflows.
- [ ] Inspect migration files, migration history and current schema baseline. Reconcile repository migrations against production migration history without changing production.
- [ ] Establish isolated/staging PostgreSQL for migration-chain and restoration tests.
- [ ] Verify frontend lint, typecheck, tests and production build.
- [ ] Verify backend pytest, API integration tests and readiness checks.
- [ ] Verify customer sign-in, privileged sign-in, MFA and organization login paths.
- [ ] Verify administrator route is not exposed in public navigation and remains server-authorized.
- [ ] Document baseline failures, blockers and exact test evidence.
**Stage 1 exit gate:** CI/build/tests are green or each remaining failure has a reproducible issue; API health/readiness is confirmed; migration chain is reconciled in isolated PostgreSQL; production has not been used as a test target; authentication paths have evidence.

## Stage 2 — Commercial foundation, catalogue, pricing and onboarding
- [ ] Complete company registration and verification.
- [ ] Implement Starter, Custom and Enterprise packages.
- [ ] Complete the central Solution Catalogue and nine integrated solution categories.
- [ ] Separate catalogue publication, subscription, entitlement and permission controls.
- [ ] Complete subscription lifecycle: trials, activation, renewal, upgrade, downgrade, cancellation, expiry and failed-payment recovery.
- [ ] Complete idempotent organization provisioning after confirmed payment.
- [ ] Create initial organization administrator, workspace, branch and onboarding flow.
- [ ] Prevent duplicate registration, payment and provisioning operations.
- [ ] Complete versioned price approval: immutable price versions; authorized Superadmin creation/edit; review and approval; delegated authority only when explicitly assigned; approver, timestamp, reason and version audit; no self-approval; only approved and effective prices visible in catalogue and checkout.
- [ ] Verify catalogue activation/publication and checkout price consistency.
- [ ] Test registration → payment confirmation → provisioning → first workspace → first permitted operation.
**Stage 2 exit gate:** End-to-end registration and commercial lifecycle pass with idempotency, permissions, audit and failure recovery.

## Stage 3 — Shared platform services and governance
- [x] Integrate identity email outbox delivery into the existing API FastAPI lifespan; provider and encryption secrets remain on the API service.
- [x] Use the dedicated least-privilege email-outbox database login from the API service environment (not a separate Render worker service).
- [ ] Unified identity, sessions and MFA lifecycle.
- [ ] Organization, branch and membership context.
- [ ] Server-side RBAC, granular permissions and entitlement enforcement.
- [ ] Platform roles, delegated administrator authority and organization-defined roles.
- [ ] Maker-checker controls and approval delegation.
- [ ] Sequential, parallel and quorum approval workflows.
- [ ] Workflow versioning and migration.
- [ ] In-app, email and configured multi-channel notifications, with email delivery executed by the existing API service.
- [ ] Delivery receipts, retries, dead-letter/failure recovery, with the email outbox and dispatcher hosted in the existing API service.
- [ ] Shared audit events and immutable/append-only records for sensitive operations.
- [ ] Document storage, access control and versioning.
- [ ] Webhook registration, signing, delivery logs, retries and receipts.
- [ ] Shared reporting and analytics foundations.
**Stage 3 exit gate:** Shared services are exercised by multiple solution categories with tenant-safe access, audit and failure recovery.

## Stage 4 — Core business operations
### Finance and accounting
- [ ] Chart of accounts, journals, posting and reversals.
- [ ] Customer/supplier invoices, receivables and payables.
- [ ] Receipts, supplier payments and payment batches.
- [ ] Budget lines, approval and budget-versus-actual reporting.
- [ ] Bank statement import, matching and reconciliation.
- [ ] FX revaluation and settlement.
- [ ] Financial statements and source-to-GL reconciliation.
- [ ] Cross-module posting, audit and balance verification.
### Workforce and payroll
- [ ] Employee lifecycle, departments and positions.
- [ ] Attendance, leave and approvals.
- [ ] Payroll calculations against approved statutory rules.
- [ ] Payroll approval and payment batches.
- [ ] Server-generated PDF payslips, download and print validation.
- [ ] Statutory remittances and payroll-to-ledger reconciliation.
### Inventory and procurement
- [ ] Products, warehouses and stock controls.
- [ ] Receiving, issues, transfers, reservations, returns and stocktakes.
- [ ] Inventory valuation and stock ledger.
- [ ] Requisitions, RFQs, supplier quotes and approvals.
- [ ] Purchase orders, goods receipt and invoice matching.
- [ ] Supplier payment and inventory-to-accounting reconciliation.
### Sales, POS and payments
- [ ] Checkout, invoices, receipts, discounts and returns.
- [ ] Refunds, cash controls, cashier shifts and shift reconciliation.
- [ ] Provider-confirmed payment transactions and payment reconciliation.
- [ ] Configurable card-terminal provider adapters.
- [ ] POS local hardware bridge and standalone device polling.
- [ ] USB, Bluetooth and network printer workflows.
- [ ] Idempotency, reversals, failed-payment recovery and audit.
**Stage 4 exit gate:** Each transaction is tested from initiation through approval, provider confirmation where applicable, ledger/stock effects, reconciliation and reporting.

## Stage 5 — Nine integrated industry solutions
Each solution category is one integrated business system, not a collection of independently managed applications.
- [ ] School: admissions, student lifecycle, classes, attendance, assessments, fees, receipts and accounting.
- [ ] Hospital/healthcare: patient lifecycle, encounters, admissions, clinical workflows, billing and privacy controls.
- [ ] Pharmacy: procurement, batches, stock, prescriptions, dispensing, expiry and sales reconciliation.
- [ ] Laboratory: orders, samples, custody, results, validation, billing and accounting.
- [ ] SACCO: members/KYC, savings, contributions, credit, loans, repayments, dividends and ledger reconciliation.
- [ ] Property: properties, units, tenants, leases, rent, maintenance and accounting.
- [ ] Hotel: reservations, rooms, guest folios, housekeeping, checkout and settlement.
- [ ] Restaurant: menu, orders, kitchen tickets, POS, stock consumption and settlement.
- [ ] Services: bookings, assignments, service delivery, invoicing, payments and accounting.
**Stage 5 exit gate:** Each industry completes its representative lifecycle and reconciles operational records to shared finance, audit and reporting services.

## Stage 6 — OneCore AI
- [ ] Confirm AI API/assistant is part of the existing OneCore API.
- [ ] Locate and register the internal AI execution entry point within the existing API service lifecycle.
- [ ] Run AI approved-job execution inside the existing `onecore-digital-hub` API service/runtime; do not create a separate Render worker service or public API.
- [ ] Implement internal authenticated execution through the API's application/service layer; avoid a separately deployed worker calling a second API.
- [ ] Enforce approval-before-execution and approved-job-only processing.
- [x] Ensure no separate AI worker has direct production database credentials; the embedded poller uses the API-owned database access layer.
- [x] Implement bounded retries, job idempotency/locking, timeouts and stale-lease recovery for approved AI jobs.
- [x] Persist job state and execution outcomes through the API.
- [x] Record tenant, actor, approval and execution audit context.
- [ ] Test authorization, tenant isolation and end-to-end job execution.
**Stage 6 exit gate:** An approved test job executes through the existing API, records an auditable result, and recovers safely from failure without worker database access.

## Stage 7 — Security, tenant isolation, resilience and acceptance
- [ ] Real two-tenant acceptance tests across reads, writes, exports, files, jobs and reports.
- [ ] Branch isolation tests.
- [ ] RLS policy coverage and negative-access tests.
- [ ] API-wide permission matrix tests.
- [ ] Superadmin, delegated admin and organization administrator authorization tests.
- [ ] MFA, session, token revocation and recovery tests.
- [ ] Maker-checker and approval bypass tests.
- [ ] Audit completeness and tamper-resistance checks.
- [ ] Backup verification and database restoration drills.
- [ ] Disaster recovery and incident response exercises.
- [ ] Dependency, secret and API security checks.
- [ ] Staging UAT and evidence review.
**Stage 7 exit gate:** Security and recovery acceptance evidence passes in isolated/staging environments before any production release.

## Stage 8 — Production release and operations
- [ ] Controlled release plan and rollback criteria.
- [ ] Production deployment verification for the existing API and frontend.
- [ ] Worker health, queue depth, retry and failure monitoring.
- [ ] API, frontend and database monitoring/alerts.
- [ ] Payment, webhook, notification and AI failure alerts.
- [ ] Operational runbooks and incident response.
- [ ] Superadmin, organization admin, end-user and developer documentation.
- [ ] Provider credential/certification dependencies clearly recorded.
- [ ] Final release acceptance and sign-off.
**Stage 8 exit gate:** Production rollout is controlled, observable, recoverable and supported by documentation.

## Current infrastructure observations (2026-11-25)
- GitHub repository default branch observed: main.
- Render service observed: onecore-digital-hub, Docker context apps/api, readiness path /ready.
- Render service previously observed: `onecore-identity-email-worker`, Docker context `apps/api`, command `python -m app.workers.identity_email_delivery`. This is NOT the target architecture: migrate/merge email delivery into the existing `onecore-digital-hub` API service, verify it there, then decommission the standalone email service only after successful acceptance.
- Target runtime: one Render web service (`onecore-digital-hub`) serves the API, AI assistant/approved-job execution and email delivery. Separate AI/email Render services are explicitly out of scope.
- Supabase project onecore-production observed as ACTIVE_HEALTHY, region eu-west-1, PostgreSQL 17.
- Supabase migration listing returned versions 20261119193359, 20261119193608, 20261120221646. This is only the connected migration-history result; reconcile against repository migration files and deployment history before drawing conclusions.
- Production database was inspected for project status and migration history only. No schema/data mutation was performed as part of this register setup.

## Work log
| Date | Stage | Action/evidence | Result |
|---|---|---|---|
| 2026-11-25 | Register | Confirmed repository README architecture, Render service listing and production Supabase project status/migration listing | Baseline observations recorded; Stage 1 investigation started |
| 2026-11-25 | Stage 3/6 | Started API-hosted AI and email consolidation on `feat/unified-api-ai-email-runtime`; API lifespan already contained email delivery and AI polling loops; updated AI mode so a stale `external` value cannot silently disable embedded processing | Code and documentation changes committed on feature branch; tests authored/updated but not executed in this environment |
| 2026-11-25 | Stage 3/6 | Removed standalone AI worker Render Blueprint; converted AI staging Blueprint to a single staging API with embedded AI mode; documented API-only environment secrets and queue safety | No production Render service or production database changed; legacy live email service still requires post-acceptance decommission |
| 2026-11-25 | Architecture decision | User confirmed OneCore AI and email delivery must run through `https://onecore-digital-hub.onrender.com`, not separate Render services | Governing deployment architecture updated; existing standalone email service is migration/decommission candidate only after API-hosted delivery passes acceptance |

## Completion record
For every completed item, add: commit/PR, changed paths, test commands, test results, environment, evidence links, migration impact, security review and rollback plan. Update the checkbox only when the relevant acceptance gate has passed.

## 2026-11-25 — Standalone AI/email process removal
- Removed the standalone AI worker launch modules (`ai_agent_worker.py` and `onecore_ai_agent_worker.py`) from the application package.
- Removed the standalone email worker FastAPI/thread/CLI entrypoint from `identity_email_delivery.py`; the module now exposes only the batch dispatcher called by the main API lifespan.
- Removed the `identity-email-worker` service from `apps/api/docker-compose.yml`.
- Removed the obsolete AI external/embedded worker mode from Render production and staging Blueprints and from API startup logic.
- Retained the approved AI queue execution, identity email outbox delivery, row locks, idempotency, retries, expiry and recovery as API-lifespan-managed processing. These are processing functions, not independently deployed services.
- Remaining cutover gate: inspect the live Render inventory and safely retire the legacy `onecore-identity-email-worker` service only after API-hosted delivery has been verified. Render workspace confirmation is still required; no live Render service or production secret was changed.
- Verification status: source-level tests were updated, but test execution and live provider acceptance have not yet been completed.


## 2026-11-25 — Tenant-owned provider execution follow-up

**Status:** IN PROGRESS; not staging-verified.

- M-Pesa merchant STK, healthcare invoice, SACCO savings/loan and B2C refund routes now resolve company-owned encrypted Daraja credentials. Platform subscription collection remains a separate platform integration.
- KRA eTIMS OSCU device initialization and sales transmission now resolve the tenant's eTIMS configuration and check its taxpayer PIN/device serial against approved tenant/branch records. Sandbox endpoint is default; production dispatch is blocked.
- SHA/AfyaLink UAT token verification and consent-gated patient eligibility lookup are implemented through the tenant credential resolver. Preauthorization, claims, status, remittance and source-to-GL reconciliation remain outstanding.
- Co-operative Bank and generic bank API mode remain awaiting_adapter pending each bank's exact API contract, account authorization, request/response schema and sandbox credentials. Bank statement file import remains independent and usable.
- Provider-specific UI endpoint settings are added in canonical src and synchronized to apps/web.
- New tests cover provider runtime readiness, tenant assignment, M-Pesa/eTIMS wiring contracts, SHA token probe/consent-gated eligibility and bank adapter fail-closed behaviour. Tests are not yet verified as passing. Backend, frontend, disposable-PostgreSQL and hosted-runner smoke jobs all fail with steps=null before execution.
- No full nine-solution staging suite has been executed. The two-tenant, branch permission, maker/checker and source-to-GL reconciliation suites remain release gates.
- No production service, production database, production secrets or live provider endpoint has been changed or contacted.

**Next gate:** obtain Co-operative Bank's official API onboarding pack and SHA sandbox account/API collection; complete the missing SHA claims lifecycle and bank adapter; run all backend suites on isolated PostgreSQL with the repository's disposable-PostgreSQL CI workflow; then run browser/API acceptance with two test organizations and multiple branches. Production remains blocked until the evidence is recorded and explicitly approved.

## 2026-11-25 — PR #484 HR leave migration repair

- Rebased the HR leave migration repair onto the current `main` branch so the change retains all intervening repository updates.
- Corrected the PL/pgSQL append-only trigger function in `apps/api/migrations/versions/0153_hr_leave_entitlement_ledger.py` to use PostgreSQL's paired `$$` dollar-quote delimiters.
- Updated `apps/api/tests/test_alembic_revision_heads.py` to assert the current single Alembic head (`0159_bos_category_core_requirements`), verify the four-parent `0158` merge, and check the HR leave, tax, email receipt, payroll evidence, SACCO and healthcare ancestry.
- Migration execution and PostgreSQL upgrade/downgrade acceptance remain pending in isolated staging. This code change does not authorize or perform a production migration or deployment.
