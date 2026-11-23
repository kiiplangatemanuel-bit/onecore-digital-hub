# OneCore BOS master implementation blueprint

**Version:** 1.0  
**Prepared:** 23 November 2026  
**Repository:** `kiiplangatemanuel-bit/onecore-digital-hub`  
**Baseline:** `main` at `955467aab78c01303e7614cc3e87604332f37da3`  
**Status:** Architecture and delivery plan; not production acceptance evidence.

## 1. Strategic objective

Evolve OneCore Digital Hub into OneCore Business Operating System (BOS): one integrated, role-driven, multi-tenant platform through which organizations manage people, money, customers, assets, inventory, services, approvals and industry workflows.

The objective is to complete and connect the existing platform, not rebuild it.

Success means an authorized organization can onboard once, activate subscribed capabilities, operate connected departments in one workspace, and trace each important business action from initiation through approval, execution, accounting and reporting.

## 2. Architecture decisions — preserve these boundaries

1. **One frontend experience.** The root `src/` tree is the Lovable-managed frontend source. `apps/web/` is its generated/synchronized deployment copy. Do not hand-edit the mirrored frontend or move the source without a separately tested Lovable/Vercel migration.
2. **One backend API.** `apps/api/` remains the FastAPI modular monolith and authoritative business API. Keep domain modules within this boundary unless measured operational needs justify a reviewed change.
3. **One production data authority.** Keep the existing PostgreSQL production database and Alembic migration chain. Do not introduce a competing database or modify production during assessment and staging verification.
4. **One identity and authorization model.** Organization, branch, membership, role, granular permission, subscription and module entitlement must be validated server-side. Client-supplied context is not authorization.
5. **One canonical platform domain and workspace.** Public pages, customer workspace and private administration remain route groups in the same application. Private administrator routes must remain absent from public navigation, search and sitemaps.
6. **OneCore AI remains subordinate to the API.** The API owns identity, authorization, approvals, provider credentials, database access and audit. The internal worker polls authenticated HTTPS API endpoints and has no production database or model-provider credentials.
7. **Preserve deployment topology.** Vercel remains the single frontend deployment; the existing Render API and internal workers remain in the existing OneCore Render project; the existing PostgreSQL production database remains authoritative.
8. **Preserve working UI and contracts.** No broad redesign, route rewrite, database replacement or destructive cleanup as part of BOS alignment.

## 3. Target capability model

### Experience and access
- Public corporate website and product discovery.
- Unified organization workspace.
- Private platform administration.
- Employee, customer and supplier experiences within authorized routes.
- Responsive mobile experience.
- One sign-in, MFA and session foundation.

### Business domains
- Finance, accounting, budgets, journals, invoicing and reconciliation.
- Billing, subscriptions, payments and refunds.
- HR, employee lifecycle, attendance and payroll.
- CRM, sales and customer lifecycle.
- Inventory, warehousing and procurement.
- POS, shifts, cash controls and returns.
- School and education.
- Hospital and healthcare.
- Pharmacy and laboratory.
- SACCO and lending.
- Property and facilities.
- Hotel, hospitality and restaurant.
- Professional services, field operations and assets.
- Developer access, API credentials and webhooks.
- Documents, reporting, audit and support.

### Shared platform services
- Identity, MFA and sessions.
- Organization, membership and branch context.
- RBAC, granular permissions and entitlements.
- Workflow, maker-checker and approval policy.
- Notifications, delivery receipts and retries.
- Documents, versions, private access and malware scanning.
- Integration registry, secrets and provider adapters.
- Audit, observability and operational health.
- Reporting, analytics and exports.
- OneCore AI usage, approval and execution controls.

## 4. Cross-module operating model

Business domains must exchange validated references and business events through explicit API/service contracts. Do not couple modules by directly writing another module's tables.

Required lifecycle examples:

| Business event | Connected capabilities | Required evidence |
|---|---|---|
| Purchase approved | Procurement → goods receipt → inventory → accounts payable → payment → reconciliation | Approval history, receipt, balanced posting and settlement evidence |
| POS sale completed | POS → stock movement → provider/cash settlement → accounting → analytics | Idempotent sale, stock ledger, verified payment and journal |
| Payroll approved | HR → payroll → payslip → payment batch → accounting | Approved calculation, restricted payslip, payment evidence and ledger |
| Customer sale | CRM/sales → invoice → receivables → payment → reconciliation | Source order, invoice, confirmed settlement and balanced posting |
| School fee received | Student account → receipt → finance ledger → statement | Student-level allocation, receipt and reconciled ledger |
| Healthcare service | Encounter → billing → payment → accounting | Authorized clinical access, itemized bill and settlement evidence |
| SACCO loan | Member/KYC → assessment → approval → disbursement → repayment → ledger | Maker-checker, member ledger and reconciled balances |

Every event-driven operation must define an owner, stable identifier, idempotency behavior, retry policy, failure state, audit record and reconciliation path.

## 5. Data, security and governance requirements

- Tenant isolation across API reads/writes, exports, jobs, callbacks and background processing.
- Branch-level scope where business records are branch-owned.
- PostgreSQL RLS and least-privilege runtime roles.
- MFA and secure privileged-session lifecycle.
- Server-side permission checks on every protected operation.
- Maker-checker separation for sensitive financial, payroll, credit and access actions.
- Append-only or immutable audit evidence for sensitive and financial actions.
- Scoped, hashed API credentials with rotation and revocation.
- Signed webhook verification, idempotency, retries and provider receipt tracking.
- Encryption, retention and restricted access for clinical, identity and KYC information.
- Backup, checksum verification, isolated restore drills and documented RTO/RPO.
- No secrets in Git, browser bundles, CI logs or documentation.

Do not bulk-change RLS policies, grants or indexes based only on advisor warnings. Review policy predicates, roles, query plans and workload first.

## 6. Subscription and organization onboarding

Retain the current Starter and Custom product direction.

- Starter exposes a fixed predefined module set.
- Custom allows selection of eligible modules with transparent prices.
- Server-side entitlements govern access; frontend navigation only reflects them.
- Registration must validate organization details and payment/verification state as configured.
- Provision organization, initial owner membership, default branch and business settings through an idempotent lifecycle.
- Ensure invitations, email verification, MFA and first-login setup are recoverable.
- Subscription upgrades, downgrades, suspension and reactivation must preserve historical data and audit records.

Do not infer that a displayed plan or successful registration screen proves provisioning or entitlement enforcement.

## 7. OneCore AI control model

1. Authenticate the user through the existing identity foundation.
2. Validate organization membership, branch scope, module entitlement and permissions.
3. Classify the requested action and its risk.
4. Require human approval for controlled actions.
5. Persist an auditable job and approval binding.
6. Let the internal worker poll the API over authenticated HTTPS.
7. Revalidate approval, actor, organization, branch, permissions and job state at execution time.
8. Execute only allow-listed API operations.
9. Persist result, failure, retry state and audit evidence through the API.
10. Notify the user of the actual outcome.

Keep production execution disabled until CI, migration, isolation, authorization, staging execution, retry/recovery and monitoring gates have passed and rollout has explicit approval. Never give the AI worker database credentials or provider API keys.

## 8. Delivery roadmap and gates

### P0 — Trustworthy platform baseline
- Reconcile the current Alembic single-head assertion with the latest migration chain.
- Restore visible GitHub Actions execution without weakening required checks.
- Run clean PostgreSQL migration upgrade and downgrade/re-upgrade only on disposable CI databases.
- Refresh the dated QA/release status against the current main commit.
- Verify actual Vercel and Render deployed commits and health endpoints using read-only inspection.
- Test customer and administrator sign-in separately, including MFA and authorization denials.
- Verify current registration plan flow and maintenance-notice UI behavior.
- Verify isolated staging database, restricted roles, backup and restore rehearsal.

**Exit gate:** repeatable CI evidence, migration-chain evidence, staging health, authentication regression results and a documented release decision.

### P1 — Complete shared platform controls
- Identity, organization, branch, permissions and entitlements.
- Shared workflow policies, maker-checker, parallel/quorum approvals and escalation.
- Durable notification delivery, provider receipts, retry and dead-letter handling.
- Document access, versioning, scanning and restore.
- Integration registry, signed webhooks and provider reconciliation.
- Audit immutability and operational monitoring.

**Exit gate:** positive and negative authorization tests, cross-tenant/branch denial tests, delivery lifecycle tests and audit evidence.

### P2 — Verify core business lifecycles
- Procurement through inventory, payables and settlement.
- POS through stock, payment confirmation and accounting.
- Payroll through payslip, payment batch and ledger.
- Sales through invoice, receivables and settlement.
- Budget approval, journals, FX and bank reconciliation.
- Customer onboarding, subscription and entitlements.

**Exit gate:** complete frontend → API → PostgreSQL → workflow/provider sandbox → reconciliation tests using isolated test tenants and data.

### P3 — Industry lifecycle acceptance
- School fee-to-ledger and student lifecycle.
- Healthcare privacy, billing and accounting.
- Pharmacy batch/expiry/dispensing and laboratory result release.
- SACCO member, savings, credit and repayment accounting.
- Property rent/lease, hotel folio and restaurant POS/stock lifecycles.
- Industry-specific roles, approvals and branch restrictions.

**Exit gate:** named specialist workflow tests, negative permission tests, reconciled accounting and documented user acceptance for each enabled industry.

### P4 — Controlled intelligence and automation
- OneCore AI staging job lifecycle.
- Business analytics and management reporting.
- AI-assisted insights with traceable source data.
- Approved automation with retries, idempotency and audit.

**Exit gate:** verified approved-job execution, rejection of unapproved actions, worker credential inspection, failure recovery and explicit rollout approval.

### P5 — Enterprise operations
- Mobile usability and accessibility.
- Offline POS synchronization and conflict handling.
- Printer, payment-terminal and hardware acceptance.
- Performance, security and resilience testing.
- Disaster recovery and operational readiness.

**Exit gate:** device/provider acceptance, performance targets, restore evidence, incident runbooks and customer UAT.

## 9. Module definition of done

A module is accepted only when evidence demonstrates:

1. User workflow and frontend states (loading, empty, error and success).
2. Real API contract and server-side validation.
3. Correct PostgreSQL persistence and transaction boundaries.
4. Tenant and branch isolation, including negative tests.
5. Role and permission enforcement.
6. Approval and audit lifecycle where applicable.
7. Idempotency, retry and failure recovery where applicable.
8. Integration/provider sandbox confirmation where applicable.
9. Automated unit, API and end-to-end tests.
10. User acceptance and operational documentation.

A route, form, database table, scaffold or mock screen alone is not acceptance evidence.

## 10. Release and change controls

- Use isolated staging resources and sanitized test data.
- Never run destructive migration or test scripts against production.
- Keep production database credentials and provider secrets out of staging and CI.
- Review migration ancestry and backup/restore before schema promotion.
- Preserve existing Render/Vercel topology unless a separately approved change is necessary.
- Do not create paid infrastructure or change hosting plans without explicit cost approval.
- Do not weaken required CI checks to work around runner allocation failures.
- Promote only the exact tested commit after explicit release approval.
- Monitor deployment health and retain rollback instructions.

## 11. Immediate action register

| Priority | Action | Current evidence / dependency |
|---|---|---|
| P0 | Resolve migration head test | PR #419 proposes updating the assertion to 0145; runtime PostgreSQL verification still required |
| P0 | Diagnose Actions runner startup | Latest inspected jobs failed with empty step lists; no executable test results |
| P0 | Refresh release acceptance report | Existing QA report is dated 17 November and cannot certify current status |
| P0 | Verify live authentication and deployments | Source changes do not prove the live Vercel/Render versions or end-to-end sign-in |
| P0 | Verify staging isolation and restore | Must use isolated resources and sanitized data |
| P1 | Complete shared workflows and notifications | Verify parallel/quorum, delivery receipts, retries and recovery |
| P2 | Reconcile finance and operational lifecycles | Use controlled fixtures and provider sandboxes |
| P3 | Complete specialist industry acceptance | Require domain-specific UAT rather than generic record CRUD |
| P4 | Verify AI worker lifecycle | Keep execution disabled until all controls and staging evidence pass |
| P5 | Certify hardware and offline operation | Physical device and provider-specific acceptance required |

## 12. Governance and reporting

Maintain one current status register with:
- Work item and owning module/service.
- Priority and dependencies.
- Code/PR reference and exact commit.
- Test commands and results.
- Environment and test-data boundary.
- Security/tenant evidence.
- Provider or user acceptance evidence.
- Known limitation and rollback plan.
- Acceptance decision and reviewer.

Use explicit states: **Not assessed**, **In progress**, **Blocked**, **Implemented — unverified**, **Verified in staging**, and **Accepted for production**.

Do not mark an item production-ready based solely on source inspection or a successful build.

## Final objective

OneCore BOS is the integrated operating environment for organizations of different sizes and industries: one workspace, one identity foundation, shared business services, connected operational and financial lifecycles, secure data boundaries and controlled intelligence.

The immediate objective is to establish trustworthy evidence for the existing platform, then complete and accept each connected lifecycle without disrupting production.
