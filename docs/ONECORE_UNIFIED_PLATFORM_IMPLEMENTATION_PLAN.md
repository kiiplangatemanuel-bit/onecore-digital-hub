# OneCore AI — Unified Platform Implementation Plan

**Decision:** Approved scope, 17 November 2026  
**Platform coverage:** All business sectors  
**Customer segments:** Small businesses, SMEs, institutions and large enterprises  
**AI authority:** Controlled execution; human approval for sensitive actions  
**Delivery model:** Incremental implementation on the existing OneCore modular monolith

## 1. Product and architecture decisions

OneCore remains one cohesive product with one canonical frontend, one shared API, one PostgreSQL database, one identity/session/MFA foundation and tenant/branch context. Business sectors are modules and workflows inside this platform, not separately deployed portals.

The existing repository architecture is authoritative:
- `src/` is the canonical frontend source; `apps/web/` is the Vercel deployment mirror maintained by the safe canonical sync workflow.
- `apps/api/` is the FastAPI backend.
- PostgreSQL and Alembic remain the schema and migration source of truth.
- Existing API contracts, role/permission checks, subscription entitlements, RLS and working workflows must be preserved.
- Do not introduce a second agent runtime, identity store, database, payment ledger or notification system. Extend the existing AI gateway and durable job worker.

All customer sizes are supported through plan/module entitlements, configurable limits and organisation-level settings. All sectors are supported through the 75-category catalogue and 22 customer workspace modules, with specialist workflows and domain-specific authorization.

## 2. Controlled AI authority model

AI is an assistant and workflow participant, not a privileged administrator.

### Allowed without a separate approval
- Read and summarize data the requesting user is already authorized to read.
- Explain, classify, extract, draft and analyse bounded tenant data.
- Prepare reports, forecasts and proposed workflow changes.
- Create non-sensitive drafts or low-risk records only when the user has the relevant create permission and the organisation has enabled that action.
- Queue reminders or other reversible, low-impact actions when explicitly enabled by an organisation administrator.

### Always require human approval before execution
- Payments, refunds, transfers, disbursements, journals and settlement actions.
- Payroll calculation finalization, approval, payment batches and statutory submissions.
- Changes to roles, permissions, MFA, credentials, organisation ownership or access.
- Credit/loan decisions, clinical decisions, prescriptions, dispensing and other regulated/safety-sensitive decisions.
- Tax filings, eTIMS submission, statutory remittance and legal declarations.
- Bulk exports, destructive operations, data deletion, tenant suspension and production configuration changes.

The approval must be performed by an authorized human other than the proposer where maker/checker applies. Approval is bound to an immutable proposal hash, exact arguments, tenant, branch, actor, permission snapshot, expiry and idempotency key. Any change to the proposal invalidates approval. AI cannot approve its own work, grant itself permissions, bypass a workflow or turn an unverified provider response into success.

## 3. Shared platform architecture

All modules must use the same services and identifiers:

1. Identity, MFA, memberships, roles, granular permissions and branch scopes.
2. Organisation provisioning, branch management, module entitlements, plans and billing.
3. Workflow and maker/checker approvals with SLA, escalation and audit.
4. Accounting ledger, payment intents, settlement, refunds and reconciliation.
5. Document storage, metadata, versioning, access grants, malware scanning and retention.
6. Notification outbox, templates, preferences, delivery receipts, retries and dead-letter handling.
7. Search and reporting read models with tenant/branch scope and export authorization.
8. Integration registry with secret references, credential rotation, provider health, webhook verification and reconciliation.
9. Append-only security/business audit and operational observability.
10. Durable background jobs with bounded retries, idempotency, visibility timeout/lease recovery and dead-letter review.

Modules may own domain models and lifecycle rules, but must not duplicate these shared services.

## 4. OneCore AI architecture

- **Gateway:** existing provider-neutral AI gateway, server-side credentials, model routing/failover, timeouts and provider health.
- **Policy engine:** checks actor, membership, organisation status, branch, module entitlement, permission, data classification, enabled feature, budget and action risk before retrieval or tool execution.
- **Context/retrieval:** tenant-filtered approved knowledge and authorized module data; minimize personal and sensitive data sent to providers.
- **Tools:** typed allow-listed tools with JSON schemas, explicit read/write scopes, validation and no arbitrary SQL, shell, URL fetch or unrestricted code execution.
- **Agent planner:** produces a structured proposal and explanation; it does not directly mutate protected business data.
- **Approval service:** maker/checker, immutable proposal, expiry, approval scope and audit.
- **Executor:** durable worker revalidates all authorization and policy at execution time, uses idempotency, executes only approved arguments and verifies the persisted result.
- **Observability:** trace ID, provider/model, token/cost usage, latency, tool proposal, approval, execution outcome and redacted error details.
- **Administration:** per-organisation feature switches, budgets, model policy, retention, data-sharing controls and action allow-lists.

Capabilities such as voice, image generation/understanding, private deployment, broad forecasting and provider integrations remain unavailable until the required provider, API, UX, safety and acceptance tests are implemented. The UI must read the backend capability response and must not advertise unavailable functions.

## 5. Cross-sector business coverage

The 75-category catalogue remains the scope register. The 22 workspace modules are the customer-facing module subset. Every sector must reuse shared identity, accounting, payments, documents, workflows, notifications, reporting and audit.

Priority domain journeys:
- Retail/POS: sale → stock movement → verified payment → tax workflow → ledger → reconciliation.
- Procurement: requisition → approval → purchase order → goods receipt → stock → supplier payable.
- HR/payroll: employee/time/leave → payroll draft → statutory calculation → human approval → payslip/payment → ledger.
- SACCO: member/KYC → application → independent assessment/approval → disbursement → repayment → ledger/reconciliation.
- School: admission → learner records → fees → receipt → ledger → parent communication.
- Healthcare: patient access controls → encounter/order → clinical review → dispensing/lab workflow → billing; AI remains decision-support only.
- Property/hospitality/services: booking/lease/work order → operational fulfilment → invoice/payment → accounting and reporting.
- Digital business: website/store/order → verified payment → inventory/fulfilment → tax and ledger.

## 6. Implementation order and exit criteria

### P0 — Stabilize the release and preserve data
- Repair GitHub Actions runner/job startup and ensure workflows execute on the PR branch.
- Require one Alembic head; test clean PostgreSQL upgrade and upgrade from the recorded production revision in an isolated database.
- Run backend, frontend, migration, live API, tenant/branch/RLS and restore tests.
- Fix the Vercel build and deploy authorization/quota blockers; verify Render API health and worker startup.
- Keep PR #99 draft and do not run production migrations or promote unverified code.

**Exit:** real CI steps and logs; green required checks; successful isolated migrations and restore; staging API/frontend/worker on the same SHA.

### P1 — Complete platform foundations
- Finish organisation owner onboarding, branch setup, staff invitations, email verification and acceptance.
- Complete module catalogue → subscription selection → payment review → entitlement activation lifecycle.
- Complete role/permission administration, branch assignment, MFA/session controls and audit.
- Complete durable multi-channel notifications, private document lifecycle, search, reports and operational dashboards.

**Exit:** owner-to-first-staff journey passes; two-tenant/two-branch negative tests pass; no mock data or frontend-only security.

### P2 — Complete the 22 workspace modules and sector workflows
- Audit each visible operation against API/schema/permission/entitlement.
- Complete missing create/read/update/archive and domain lifecycle actions, not just routes or generic record CRUD.
- Verify cross-module events, balanced accounting, payment settlement, stock and document consistency.
- Use the 75-category acceptance register; attach route-specific evidence and customer UAT.

**Exit:** every module has route-specific workflow, permission, tenant/branch, regression and UAT evidence. No category is accepted based on a screen or stub.

### P3 — Complete payments, statutory and external integrations
- M-Pesa, bank, card-acquirer, email/SMS/WhatsApp, object storage/scanner and webhook contracts.
- KRA eTIMS only through approved official integration methods; separate invoice transmission from tax return filing/payment.
- Kenyan payroll rules must be effective-dated, configurable and independently verified against current official requirements.
- Co-operative Bank physical terminal support requires its official ECR/terminal protocol or SDK, sandbox and device UAT; ChapaPay e-commerce is a separate product integration.

**Exit:** provider sandbox/contract tests, signature/replay tests, reconciliation and real authorized merchant UAT.

### P4 — Complete OneCore AI safely
- Complete capability registry and accurate UI availability.
- Add policy-enforced retrieval and typed allow-listed tools.
- Add immutable proposal/approval/execution lifecycle and action risk tiers.
- Add tenant/branch-aware AI reporting, forecasting, anomaly detection and document intelligence.
- Add budgets, cost attribution, provider failover, retention controls, prompt-injection defenses and redacted traces.
- Add evaluation suites for factuality, permission denial, data leakage, prompt injection, action correctness and human-approval enforcement.

**Exit:** every enabled AI capability has provider/configuration checks, tests, tenant-isolation evidence, audit trail, cost controls and human approval proof for sensitive actions.

### P5 — Production and enterprise acceptance
- Load, concurrency, abuse, security and accessibility tests.
- Backup/PITR and restore rehearsal with measured RPO/RTO.
- Monitoring, alerting, incident response, rollback and release runbooks.
- Customer acceptance for small business, SME, institution and enterprise roles.
- Formal sign-off for every production integration and regulated workflow.

**Exit:** no open critical/high security defects; restore and rollback proven; operational owner and customer acceptance recorded.

## 7. Release safety rules

- Never claim a feature is complete without automated tests and relevant staging/provider/customer evidence.
- Never use production as a test environment or apply migrations without a reviewed backup/restore path.
- Never create paid cloud resources, staging branches or subscriptions without explicit cost approval.
- Never put provider secrets in source control, frontend bundles, tenant-visible configuration or AI prompts.
- Never bypass existing business permission checks, tenant RLS, branch scope, maker/checker or provider settlement.
- Never replace real API data with hardcoded/demo data to make a screen appear functional.
- Keep the release candidate draft until all required checks pass. Deploy the exact reviewed commit and retain rollback capability.

## 8. Current known blockers at approval

The repository QA register and PR #99 currently report: GitHub Actions jobs failing before executable steps; Vercel build quota/API authorization blockers; production Alembic state at 0091 while branch migrations require clean and upgrade-path validation; Render still on the previous known-good release; AI worker not configured/verified in Render; no staging approved-job evidence; no certified Co-operative Bank terminal protocol/sandbox/device test; and incomplete module/category acceptance evidence.

These are work items, not assumed resolved. Staging resource creation and paid service changes require explicit approval. Production remains unchanged until release gates pass.
