# OneCore Feature Gap Implementation Plan
Version: 1.0
Status: Approved implementation baseline
Comparison baseline: Public AppKings solution and service catalogue reviewed on 15 December 2026
Repository: onecore-digital-hub

## 1. Purpose

Close the verified capability gaps identified in the AppKings comparison while preserving the OneCore Business Operating System blueprint. OneCore remains one integrated, multi-tenant business platform: one organisation identity, one authoritative data foundation, shared controls, and integrated workflows.

This plan does not authorize copying AppKings' product names, proprietary implementation, marketing content, or product architecture. It identifies customer problems and capability areas that OneCore should support.

## 2. Non-negotiable architecture constraints

1. Reuse the existing FastAPI application, PostgreSQL database, SQLAlchemy/Alembic migration chain, tenant and branch context, and existing database roles.
2. Reuse existing OneCore users, login, MFA, sessions, organisation memberships, role/permission policies, and entitlement checks. No parallel identity store or module-specific login.
3. Reuse shared organisation, workflow/approval, notification, document, audit, reporting, finance, integration-registry and event services.
4. Each business record has one authoritative owner. Other categories consume it through documented service contracts/events; they must not create competing ledgers or duplicate master records.
5. All tenant-owned records carry organisation scope and, where relevant, branch scope. Enforce authorization in API/service layers and PostgreSQL RLS; UI hiding is not authorization.
6. Platform-global administration is separate from tenant operations, requires existing privileged platform roles, MFA where required, least privilege and immutable audit events.
7. Financial effects are posted through Finance & Accounting and its general ledger. Operational modules may calculate source amounts but may not maintain shadow accounting balances.
8. Use idempotent commands, transactional boundaries, outbox/event patterns, retry-safe consumers and reconciliation for external integrations.
9. Migrations must be additive, reviewed, tested on disposable PostgreSQL and isolated staging, with upgrade/downgrade/re-upgrade and backup/restore verification. No direct production migration during development.
10. Do not represent a scaffold, module manifest, mock UI or API placeholder as implemented. A capability is complete only after its backend, UI, authorization, audit, tests, documentation and acceptance evidence pass.

## 3. Capability placement and target scope

### 3.1 Platform & Intelligence

#### A. Advanced Business Intelligence
Scope:
- Executive dashboards and KPI definitions across organisations, branches and purchased solution entitlements.
- Budget-versus-actual, cash flow, revenue, inventory, workforce and service delivery reporting.
- Forecasting and risk indicators, with explainable inputs and confidence/limitations.
- Saved reports, scheduled exports and controlled sharing.
- Natural-language questions only over permission-filtered, approved datasets.

Implementation:
- Extend existing BI APIs and reporting services; do not introduce a second analytics database as a prerequisite.
- Define governed metric catalogue, data ownership, freshness, aggregation rules and row-level/column-level access.
- Use asynchronous jobs for expensive report generation and existing notification/document delivery.
- Prevent AI or analytics from bypassing permissions or altering source transactions.

Acceptance:
- Reconcile every financial KPI to Finance & Accounting.
- Demonstrate tenant/branch isolation and role-filtered dashboards.
- Verify scheduled report idempotency, export access, audit records and query performance.
- Document metric definitions and data freshness.

#### B. Enterprise Document and Records Management
Scope:
- Classification, numbering, metadata, templates, versioning, review/approval, signatures, retention, archive, retrieval, legal hold and authorized disposal.
- Checksums, file-version lineage, access logs, restore tests, expiry reminders and secure sharing.
- OCR and AI summaries as optional assisted features, never as authorization decisions.

Implementation:
- Extend the existing document centre and document engine. Keep binary objects in the configured private object storage; PostgreSQL stores metadata, ownership, lifecycle and references.
- Link documents to existing organisation, employee, customer, contract, project, transaction and workflow records.
- Apply document-level access policy, signed short-lived access, malware/type/size validation and retention policy.
- Require independent authorized approval for disposal; legal hold blocks destruction.

Acceptance:
- Verify version integrity/checksums, private access, cross-tenant denial, legal hold, dual-control disposal and restore.
- Ensure archive retains every linked file version and full audit history.

#### C. Help Desk and IT Service Management
Scope:
- Customer accounts, tickets, queues, priorities, assignment, SLA timers, escalation, replies, attachments, incident/problem/change records, knowledge base, CSAT and service analytics.
- Support intake from existing website forms and configured email/chat channels.
- AI classification and suggested replies are assistive and require human review.

Implementation:
- Extend existing support ticket functionality and customer/portal identity; do not create a new customer login database.
- Connect tickets to CRM customers, contracts, projects, incidents, documents and notifications using stable references.
- Support tenant customer tickets separately from internal platform operations.
- Add SLA clock policies, escalation rules and operational dashboards.

Acceptance:
- Test full ticket lifecycle, reassignment, SLA breach, escalation, attachment permissions, customer visibility and audit.
- Verify external channel retries do not duplicate tickets or messages.

#### D. Central CMS and Media Management
Scope:
- Governed pages, news, blog, careers, product/solution catalogue, partner content, events, case studies, FAQs, documentation and landing pages.
- Draft/review/approve/schedule/publish/archive, version history, preview, localization, SEO and emergency publishing.
- Media asset folders, tags, variants, licensing, usage tracking, duplicate detection, private/public delivery rules and restore.

Implementation:
- Extend existing CMS and media scaffolds using shared identity, documents, audit, approvals and storage.
- Separate public published content from draft/admin content. Public endpoints expose only published and approved versions.
- Reuse existing brand and product catalogue data where appropriate; avoid a parallel product master.

Acceptance:
- Verify approval workflow, scheduled publication, rollback, language fallback, SEO metadata, media rights metadata and public/private access separation.

#### E. Mobile and Hardware Integration
Scope:
- Responsive/PWA and native-client-ready APIs, offline-safe queues, push notifications, device registration/revocation and device audit.
- QR/barcode scanning, camera capture, Bluetooth/USB peripherals, receipt printers, cash drawers, biometric attendance devices and POS terminals.
- Hardware integrations must be adapter-based and explicitly configured.

Implementation:
- Extend existing API and integration registry. Device identities are not user identities; devices are registered against an organisation/branch and authorized service account/policy.
- Store offline commands with idempotency keys and conflict handling. Never permit offline clients to bypass approvals or tenant checks.
- Provide capability detection and supported-device matrix before claiming compatibility.

Acceptance:
- Test revoked devices, replay protection, offline conflict recovery, tenant/branch boundaries, printer/scanner adapters and device audit.

#### F. Shared Communications: SMS, USSD and Shortcodes
Scope:
- Bulk and transactional SMS, two-way messaging, templates, consent/opt-out, delivery receipts, USSD menus and shortcode provider adapters.
- Tenant-configured providers, sender IDs, rate limits, budgets and delivery analytics.

Implementation:
- Build on shared notification and integration services. Credentials are encrypted and tenant-scoped; no provider secret in frontend or logs.
- Enforce consent, purpose, opt-out, rate limiting, spend limits and delivery idempotency.
- Provider-specific functionality is adapter-based; availability depends on provider contracts and regulatory approval.

Acceptance:
- Use provider sandbox/staging first; verify callback signatures, retries, opt-out, spend caps, delivery receipts and secret rotation.

### 3.2 Inventory & Supply Chain

#### G. Fleet Management
Scope:
- Fleet asset register, ownership/lease, vehicle documents, drivers, assignments, trip requests, dispatch, odometer, fuel, maintenance, inspections, incidents, insurance and expiry alerts.
- Route and location tracking only through approved providers/devices and explicit customer configuration.
- Fleet cost reporting with approved cost allocations to Finance.

Implementation:
- Reuse inventory/asset register, procurement, supplier, document, workflow, employee/driver, branch and finance services.
- Vehicle is a typed asset; maintenance parts are inventory issues; fuel purchases and service invoices flow through procurement and finance.
- Driver assignment references existing employee/person records; do not duplicate staff identities.

Acceptance:
- Verify vehicle lifecycle, driver eligibility, service schedules, fuel reconciliation, inventory consumption, document expiry and finance postings.

#### H. Agricultural Production Management
Scope:
- Farm/block/field registry, crop cycles, planting, inputs, labour, irrigation, scouting, harvest forecasts, harvest batches, grading, packing, cold-chain, traceability and export dispatch.
- Configurable crop-specific workflows and traceability from field to customer shipment.

Implementation:
- Extend inventory and supply-chain product/lot/batch models with agricultural production records.
- Link labour to People & Workforce, input procurement to purchasing/inventory, harvest to stock lots, sales/export to Sales & Customer Operations and costs to Finance.
- Keep agronomic measurements and operational data distinct from financial ledger entries.

Acceptance:
- Trace a harvested batch back to field, crop cycle, inputs and responsible activities; trace forward to packing and customer shipment.
- Verify stock, waste, cost allocation and recall traceability.

#### I. E-Dairy Management
Scope:
- Farmer/supplier onboarding, collection centres, milk intake/weighing, quality tests, pricing, rejected milk, processing batches, packaging, cold-chain, deliveries, farmer statements and settlement.
- Equipment calibration and quality-control evidence.

Implementation:
- Reuse customer/supplier, identity/KYC where applicable, inventory lots, procurement, quality records, documents, notifications and finance.
- Every intake creates traceable stock/lot events; settlement is posted through Finance & Accounting.
- Link cooperative membership to existing SACCO/member capability only where the organisation has purchased and enabled it; do not duplicate member masters.

Acceptance:
- Verify intake scale/quality data, rejection reasons, batch traceability, farmer settlement reconciliation, stock balances and tenant isolation.

### 3.3 Education Management

#### J. Library Management
Scope:
- Catalogue, classification, copies, barcodes/RFID adapter, members, circulation, reservations, renewals, fines, acquisitions, serials, digital resources and inventory.
- Connect students, staff, courses and campuses to existing education records.

Implementation:
- Extend Education Management and its existing student/staff identity references.
- Library copy is an asset/item; fines and payments flow through Finance; notices use shared notifications; digital content uses the document service.
- No independent student or staff accounts.

Acceptance:
- Verify circulation rules, copy-level availability, reservations, overdue notices, fines, reversals, branch scope and student/staff authorization.

#### K. Advanced Academic Administration
Scope:
- Admissions, programmes, curriculum, course registration, timetabling, examinations, grading, transcripts, progression, lecturer allocation, attendance, student/parent portals, hostels, catering, research and academic library integration.
- Support configurable academic calendars, campuses and institution policies.

Implementation:
- Extend Education Management using one student/person record, one course/programme catalogue and shared workflow/document/finance services.
- Fees, refunds and scholarships integrate with Finance; hostel/catering inventory integrates with Supply Chain; HR staff link to People & Workforce.
- Maintain strict separation of educational records and unrelated business/clinical data.

Acceptance:
- Verify admissions-to-graduation lifecycle, grade approval and transcript audit, fee reconciliation, portal access, campus boundaries and privacy.

### 3.4 Finance & Accounting / People & Workforce

#### L. Pension Administration
Scope:
- Pension scheme configuration, employer/employee membership, contribution schedules, payroll deductions, employer contributions, investment/fund valuation imports, vesting, beneficiary records, claims, retirement benefits, statements and regulatory reports.
- Support defined-contribution and configurable defined-benefit workflows only after legal/actuarial rules are validated.

Implementation:
- Build as a finance/workforce capability with member references to existing employees or customer/member records, not a separate identity.
- Payroll supplies approved deductions; Finance owns contribution liabilities, cash movements and reconciliations.
- Scheme assets/valuations are imported through controlled integrations and are not treated as verified balances until reconciled.
- Sensitive beneficiary and financial data require restricted access, purpose limitation and audit.

Acceptance:
- Reconcile payroll deductions, employer contributions, scheme receipts, member statements and benefit payments.
- Obtain jurisdiction-specific legal, actuarial and regulatory review before production.

### 3.5 Financial Institutions

#### M. Risk-Based Supervision
Scope:
- Supervised institution registry, risk taxonomy, assessment questionnaires, inherent/residual risk scoring, evidence, inspections, supervisory plans, findings, corrective actions, deadlines, escalations and supervisory reporting.
- Configurable scoring methodology, versioned rules and reviewer sign-off.

Implementation:
- Place inside Financial Institutions as a restricted regulatory/supervisory capability, not an ordinary tenant-facing feature.
- Reuse identity, permission, workflow, document, audit, reporting and notification engines.
- Enforce regulator/institution data boundaries, segregation of duties and access logging. Do not expose one institution's records to another.
- Risk scores are explainable and versioned; no opaque AI-only regulatory decisions.

Acceptance:
- Verify scoring reproducibility, methodology versioning, evidence chain, reviewer approval, corrective-action lifecycle and strict institution isolation.

## 4. Delivery releases and dependencies

### G0 — Architecture and repository readiness
- Inventory current API routers, services, models, migrations, frontend routes, feature entitlements and module manifests.
- Confirm which existing code is production-grade, partial, scaffold or documentation-only.
- Map authoritative data owner and integration contracts for every proposed capability.
- Resolve the existing Corporate Management Suite PR #511 CI failures independently; do not merge it as a prerequisite without passing checks.
- Publish capability register and test matrix.

Exit: architecture review signed off; no duplicate service/database proposal; migration graph is linear/valid or intentionally merged.

### G1 — Shared foundations
Recommended sequence:
1. Document and records lifecycle.
2. Support/help desk and SLA engine.
3. Communications provider abstraction (SMS first, USSD/shortcodes only with provider feasibility confirmed).
4. CMS and media governance.
5. BI metric catalogue and permission-aware reporting.
6. Device registry and adapter contracts.

Exit: each shared foundation has APIs, UI, authorization, audit, tests and staging acceptance. Do not start dependent industry workflows before their shared contracts are stable.

### G2 — Operational industry systems
Recommended sequence:
1. Fleet Management.
2. Agricultural Production.
3. E-Dairy Management.
4. Library Management.

Exit: end-to-end operational lifecycle, inventory/finance integration, traceability and branch/tenant controls pass.

### G3 — Institutional systems
Recommended sequence:
1. Advanced Academic Administration.
2. Pension Administration.
3. Risk-Based Supervision.

Exit: policy configuration, segregation of duties, regulatory review where applicable, audited approvals and complete acceptance.

### G4 — Cross-category hardening
- Cross-category integration tests and event reconciliation.
- Tenant/branch RLS and negative authorization matrix.
- Concurrency, idempotency, retry, duplicate callback and failure-recovery tests.
- Performance and observability.
- Backup/restore and retention/legal-hold tests.
- Accessibility, responsive UI and operator documentation.
- Staging UAT with representative customer roles before production release.

## 5. Definition of Done (mandatory for every capability)

A capability may be labelled complete only when all items pass:
- [ ] Approved domain model and data ownership documented.
- [ ] Additive migration reviewed and tested on disposable PostgreSQL.
- [ ] API schemas, validation and service layer implemented.
- [ ] Existing authentication, entitlements and authorization enforced.
- [ ] Tenant and branch RLS verified, including negative tests.
- [ ] Maker-checker approvals used for sensitive/high-risk actions.
- [ ] Audit events recorded for create, update, approve, reject, export and disposal actions as applicable.
- [ ] Frontend workflows integrated into the existing OneCore workspace and navigation.
- [ ] Shared documents, notifications, reporting, finance and integrations reused where applicable.
- [ ] Unit, API, integration, concurrency and security tests pass.
- [ ] Migration upgrade/downgrade/re-upgrade and restore test pass.
- [ ] Staging UAT and operational documentation completed.
- [ ] Monitoring, alerts, support ownership and rollback plan documented.

## 6. Security and data governance matrix

| Data/workflow | Required control |
|---|---|
| Tenant business records | Organisation scope, branch scope where relevant, PostgreSQL RLS |
| Platform-global CRM/support | Privileged platform role, MFA, least privilege, audited access |
| Student, employee, pension and financial data | Purpose-based access, restricted fields, export audit |
| Regulatory supervision | Regulator/institution separation, evidence integrity, reviewer segregation |
| Documents and media | Private storage, signed access, version/checksum, retention/legal hold |
| Device and provider credentials | Encrypted secrets, scoped credentials, rotation and revocation |
| Messaging | Consent, opt-out, rate/spend limits, callback verification |
| AI and analytics | Permission-filtered data, traceable sources, human approval for consequential decisions |

## 7. Explicit non-goals and safeguards

- No second database, identity provider, customer directory, employee directory or finance ledger.
- No bypass of existing subscription entitlements or solution-category packaging.
- No automatic production deployment or production migration as part of feature development.
- No assumption that every external provider, device or regulatory interface is available in every country.
- No claim of live GPS, biometric, USSD, SMS or payment support until a real adapter has been configured and tested.
- No automatic AI approval of payments, employment, academic grades, pension benefits or regulatory findings.

## 8. Capability status register

Initial status is based on repository inspection and must be refreshed during G0. “Existing foundation” does not mean complete.

| Capability | Repository evidence/status | Target release |
|---|---|---|
| Advanced BI | API/tests exist; module manifest says scaffold | G1 |
| Enterprise records management | Document centre exists; broader module says scaffold | G1 |
| Help Desk / ITSM | Support-ticket foundation exists; advanced portal says scaffold | G1 |
| CMS / Media | CMS and media module manifests say scaffold | G1 |
| Mobile / Hardware | Module manifest says scaffold | G1 |
| SMS / USSD / Shortcodes | Shared notifications/integrations exist; full provider workflows not verified | G1 |
| Fleet | Full workflow not verified | G2 |
| Agriculture | Full workflow not verified | G2 |
| E-Dairy | Full workflow not verified | G2 |
| Library | Full workflow not verified | G2 |
| Academic Administration | Existing education foundations require detailed audit; full scope not verified | G3 |
| Pension | Full workflow not verified | G3 |
| Risk-Based Supervision | Full workflow not verified | G3 |

## 9. First implementation increment

The first code increment after this plan must be G0:
- Produce a repository-backed capability inventory with exact routes/models/services/migrations/tests.
- Confirm which existing document, support, BI, CMS, media, notification and integration APIs can be extended.
- Identify existing migration heads and frontend route conventions.
- Create an implementation issue/PR sequence with small, reviewable increments.
- Do not generate all module schemas in one speculative migration.

This plan is the governing delivery baseline for the AppKings capability-gap programme. Any change to data ownership, shared services, identity, tenant boundaries or solution-category placement requires an explicit architecture review.
