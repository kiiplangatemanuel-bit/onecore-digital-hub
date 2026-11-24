# OneCore shared services, workflow engine and production verification

## Architecture boundary

OneCore remains a modular monolith: one frontend, one API, one PostgreSQL database, one identity/MFA flow, and tenant/branch context established by the API. Industry capabilities are modules inside that boundary, not separate deployments or databases.

Shared service contracts are provider-neutral. Industry modules call the shared API/service boundary rather than implementing their own payment, accounting, notification, document, or reporting infrastructure.

## Existing shared-service foundations

| Capability | Existing implementation boundary | Integration/acceptance requirement |
|---|---|---|
| Accounting | Accounting journal, invoice, payment, period, budget, fixed-asset and statement APIs/services | Every posting is balanced, tenant/branch scoped, period checked, idempotent where externally retried, and audited |
| Payments | M-Pesa intents, callbacks, refunds and settlement APIs; bank/payment provider configuration | Verify signatures, callback replay/idempotency, reconciliation and settlement; never mark paid from an unverified client response |
| Documents | Managed-file, share and version models; object-storage provider status | Private object storage, tenant-scoped metadata, expiring access, malware/content checks and audit |
| Notifications | Notification provider registry and delivery workers/outbox foundations | Persist before dispatch, retry with bounded backoff, deduplicate, record provider outcome, and expose delivery status |
| Communication | Email, SMS and WhatsApp provider configuration; communication-centre module | Consent/preferences, templates, delivery receipts and provider-specific rate limits |
| Reporting | Accounting statements/cash-flow, CRM analytics and operational module queries | Tenant/branch scoped read models, date/timezone rules, export permissions and auditable report access |

Provider readiness in /api/v1/integrations means environment configuration is present; it is not proof that credentials are valid or that a provider transaction succeeds. Run provider sandbox/contract tests before enabling a provider for a tenant.

## Integration-test coverage and remaining proof

The release-candidate backend suite now includes:
- Accounting: balanced journal posting, audit persistence, trial-balance totals and cross-tenant account rejection.
- Payments: M-Pesa STK/B2C callback settlement, amount/phone/conversation matching, duplicate provider receipt rejection, ambiguous initiation recovery and statement reconciliation.
- Documents: private-object upload contract, malware-scan gate, SHA-256 metadata, tenant-prefixed object key, immutable first version and audit record (S3 and scanner are mocked in CI).
- Workflow: branch-scoped notification fan-out, encrypted outbox idempotency, overdue-time handling, MFA challenge single-use and factor-removal regressions.
- Production database: forced-RLS readiness checks for tenant and account/MFA tables, plus least-privilege API/worker role tests.

These are automated CI tests against disposable SQLite/PostgreSQL fixtures; they are not live Safaricom, SMTP, S3/ClamAV, or customer-tenant UAT. The central Business Intelligence/Advanced Analytics module remains a scaffold. Existing accounting trial-balance/cash-flow and customer/supplier statement endpoints are the current reporting surface; do not describe the cross-module report builder, scheduled exports or predictive analytics as production-complete.

## Configurable workflow engine

The workflow_engine API is backed by the existing tenant-owned records table and audit_events; it adds no database or identity store. It supports sequential steps and parallel `any`/`all`/`quorum` decisions within each step, plus definition version snapshots and controlled migration of pending instances.

- GET /api/v1/workflows/definitions — list organization-visible definitions.
- POST /api/v1/workflows/definitions — create a sequential approval chain (organization manage permission).
- POST /api/v1/workflows/instances — start a workflow for an allowed module (create permission).
- GET /api/v1/workflows/tasks — list pending tasks assigned to the current user or their membership role.
- GET /api/v1/workflows/instances/{id} — read one tenant/branch-visible instance.
- POST /api/v1/workflows/instances/{id}/decision — approve/reject the current step (update permission).
- GET /api/v1/workflows/escalations/due — list overdue tasks for organization administrators.
- GET /api/v1/workflows/notifications — list notifications addressed to the current user or membership role.
- POST /api/v1/workflows/notifications/{id}/read — mark the current user's notification as read.

Definitions support ordered steps, user/role assignment, SLA hours, maker/checker, and parallel approval modes (`any`, `all`, `quorum`) for explicit user assignees. Approver resolution is constrained to active members authorized for the workflow branch. A maker cannot approve their own request when maker/checker is enabled. Definition edits create version snapshots; pending instances can be migrated only to the current definition version with an explicit active-step key mapping. Decisions, version changes and lifecycle events are written to the existing audit log in the same transaction.

Automated in-app escalation now runs from the API lifespan every five minutes. A PostgreSQL advisory lock prevents duplicate dispatch across API instances; each overdue workflow step creates one tenant/branch-scoped notification for the configured escalation role (default `org_admin`) and assigned users. The next approval step resets its escalation marker. Assignment, next-step and final-decision notifications are written in the same transaction as the workflow change. The workspace exposes the notification inbox and per-user read state.

Notification implementation is broader than in-app delivery: workflow events can enqueue email through the identity-email outbox and opt-in SMS/WhatsApp through an encrypted, idempotent channel outbox. The dedicated worker code supports bounded retries and provider receipt callbacks; provider acceptance is distinct from final delivery. Push and generic webhook fan-out are not established by this workflow path. Runtime worker provisioning, live provider credentials, delivery receipts and restart/retry recovery still require environment-level acceptance. Parallel/quorum decisions and explicit pending-instance version migration are implemented in the API; they still require persisted HTTP-level, concurrent-approval and migration acceptance tests. Explicit assignees must be active members of the same organization and authorized for the workflow branch.

## Industry module integration map

- School: learner/class/enrollment/attendance/assessment APIs and school advanced workflows.
- Hospital: hospital operations and healthcare privacy APIs.
- Pharmacy and laboratory: pharmacy/lab workflows, stock and controlled status transitions.
- SACCO: membership, savings/ledger and loan application/repayment workflows.
- Property: properties, units, tenants, leases, rent invoices, maintenance and inspections.
- Hotel: rooms, guests, reservations, housekeeping and folios.
- Restaurant: menu, tables, orders, kitchen tickets, shifts and waste.
- Other industries: work orders, assets, quality inspections, field activities and sites through the generic industry register.

Each industry module must call shared accounting/payment/document/notification/reporting services through the same organization and branch context. Clinical, financial, statutory and safety-sensitive decisions still require domain-specific validation and authorized human review.

## Production verification gates

Production readiness is not inferred from a successful build. Execute and retain evidence for every gate below against the release candidate and a non-production tenant dataset first.

1. **Database and tenant isolation**
   - Use two organizations and at least two branches per organization.
   - Verify cross-organization reads, writes, updates, exports, object URLs and identifier substitution are denied.
   - Verify branch-limited users cannot access another branch through list, detail, report, search, workflow or file routes.
   - Verify production API DB role is non-superuser and NOBYPASSRLS; all critical tenant tables have enabled and forced RLS plus policies.
2. **MFA regression**
   - Password login issues a fresh one-time challenge.
   - Valid code succeeds once; replay, expiry, missing/disabled factor and changed auth version fail.
   - A failed/replayed challenge never creates a dashboard session; successful MFA creates a session and reaches the unified workspace.
   - Do not modify the existing challenge implementation as part of shared-service work.
3. **Integration tests**
   - Run backend unit/API tests, frontend unit/integration tests and real frontend-to-API tests.
   - Exercise accounting posting/reversal, M-Pesa callback signature/replay, payment reconciliation, document authorization, notification retries, workflow maker/checker and all industry lifecycle transitions.
   - Test external providers in sandbox; assert idempotency under duplicate callbacks and retries.
4. **Backup and restore**
   - Confirm automated backup/PITR retention and encryption with the database provider.
   - Restore the latest backup into an isolated recovery project/database (never over production).
   - Run migration/head checks, row-count and referential-integrity checks, tenant/RLS checks and a smoke login against the restored copy.
   - Record recovery point (RPO), recovery time (RTO), restore operator and evidence.
5. **Monitoring and operations**
   - Monitor /health and /ready, API latency/error rates, database saturation, queue age, payment callback failures, notification delivery, backup freshness and security events.
   - Alert on sustained failures and overdue queues; test alert delivery and incident acknowledgement.
6. **Deployment**
   - Confirm the exact release commit and branch for both apps/web and apps/api.
   - Require CI green, reviewed migration plan, environment-variable parity, rollback artifact and health/readiness checks.
   - Deploy backend/frontend in a controlled order; verify the same intended release is served on the single production domain and path-based routes.
   - Do not change the live Render branch, merge the current draft PR, or promote a preview to production without release approval.
7. **UAT**
   - Run scripted scenarios with organization admins, branch managers, finance approvers, school/hospital/SACCO operators and read-only users.
   - Capture expected/actual outcomes, role, tenant, branch, test data reference, defect severity and sign-off.
   - No production launch while any critical tenant-isolation, MFA, financial-integrity or data-recovery test is failing.

## Current release boundary

The workflow task queue, assignment/decision notifications and overdue escalation are implemented in the release-candidate branch. A production security hotfix has enabled forced RLS on all 178 public tables, removed direct anon/authenticated table and function access, and restricted the email outbox grants; the matching Alembic migration remains to be recorded by the next controlled deployment. Production MFA code was left unchanged; challenge single-use, expiry, auth-version and missing-factor regression tests are included. The verified Vercel domains are onecore.co.ke and www.onecore.co.ke, and the Render API readiness endpoint returned HTTP 200 after its CORS update. The Render worker Blueprint is prepared but not provisioned because the workspace needs billing information for the paid worker plan. Production release remains blocked on CI for the latest head, migration deployment, worker SMTP/role configuration, complete reporting scope, external-provider sandbox checks and customer UAT sign-off.
