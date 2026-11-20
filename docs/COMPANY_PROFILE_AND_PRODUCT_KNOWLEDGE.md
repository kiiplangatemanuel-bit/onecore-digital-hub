# OneCore Technologies Ltd — Company and Product Knowledge Map

## Company profile

The public company profile in the OneCore website describes OneCore Technologies Ltd as a Kenyan technology company delivering infrastructure, security, mobile development, data and financial integration services. Its positioning is to bring these disciplines together so customers can work with one accountable technology partner across systems that support day-to-day operations.

This profile is based on the repository's public website source and product catalogue. It is not a substitute for verified corporate registration records, statutory filings, certifications, customer references or signed commercial agreements.

## Published service lines

### Cloud and infrastructure
Application deployment pipelines, managed hosting environments, infrastructure provisioning/configuration, monitoring, backups and recovery planning, capacity planning and cost management.

### Security
Security assessments, access-control design and review, infrastructure hardening, identity and privileged-access practices, remediation guidance and follow-up.

### Mobile applications
Android, iOS and cross-platform applications, backend/API integration, release management and app-store publishing.

### Data and analytics
Database design and administration, reporting pipelines, business-intelligence dashboards, data migration and consolidation, data quality and governance.

### Financial technology and integrations
M-Pesa integration and payment reconciliation, payment collection and settlement, accounting automation, multi-currency financial management, bank integrations, KRA eTIMS integration, SHA integration, payroll statutory deductions/remittances and financial reporting/reconciliation.

## OneCore Digital Hub

OneCore Digital Hub is the unified, role-driven, multi-tenant business platform in the repository. It is designed around one shared identity/session/MFA foundation, one organization-aware workspace, a canonical module catalogue, shared API contracts and a PostgreSQL-backed data layer.

Its business and industry scope includes:

- Business core: finance and accounting, billing and payments, CRM, point of sale.
- People and administration: HR and payroll, organization administration, developer console.
- Operations and supply chain: inventory and warehouse, procurement and suppliers, workflow and approvals.
- Industry solutions: school, hospital and healthcare, pharmacy, laboratory, SACCO and microfinance, property, hotel, restaurant, industry and manufacturing.
- Shared services: documents and files, reports and analytics, website and digital presence.
- Cross-platform capabilities: identity, subscriptions, integrations, audit, notifications, support, documentation and governed AI assistance.

The platform's module registry currently defines 22 tenant modules. The wider 75-category master feature register describes a larger product and ecosystem scope. Those two inventories serve different purposes: the module registry drives the current workspace catalogue; the 75-category register is a traceability and planning taxonomy.

## How OneCore differentiates access

A module is available only when the relevant platform entitlement, organization activation and effective user permission all allow it. Branch scope further limits records and actions where configured. A subscription does not automatically grant every staff member access, and enabling a module does not grant user permissions.

Root Superadmin platform privileges are distinct from organization administrator roles. Organization users operate within their own tenant and branch boundaries.

## Shared platform principles

- One identity and session foundation rather than duplicate logins for each module.
- One API authority for business operations and tenant authorization.
- Shared finance, billing, inventory, workflow, documents, reporting and audit capabilities.
- Explicit module dependencies and controlled entitlements.
- Idempotent payment, inventory and other side-effecting operations.
- Maker-checker separation for high-impact approvals.
- Tenant- and branch-scoped queries, exports, jobs and attachments.
- Provider onboarding, signed callbacks, error handling and reconciliation before external integrations are treated as live.
- Staging, automated tests, UAT, backup/restore evidence and controlled release promotion.

## Cross-module examples

- POS sale → payment allocation → inventory issue → receipt → settlement reconciliation → accounting.
- Procurement requisition → approval → purchase order → goods receipt and inspection → accepted stock → supplier invoice matching.
- Attendance and approved payroll → payslip → payment batch → statutory remittance → finance.
- School admission and enrolment → assessment and attendance → fee charge/payment → receipt and ledger.
- Patient encounter → authorized clinical order → pharmacy dispensing or laboratory result → billing and inventory/finance.
- SACCO member/KYC → savings → loan application and credit review → approval/disbursement → repayment and ledger.
- Hotel reservation → room allocation → housekeeping → guest folio → checkout and settlement.

These are integration patterns. The exact availability of each step depends on the deployed module, configuration, provider onboarding and acceptance evidence.

## AI governance

The master product register describes AI as a cross-platform capability, not an unrestricted separate tenant or a substitute for a module permission. AI features must respect the active organization, branch, user role, module entitlements, usage controls, human approvals, audit and retention. The documented architecture places production database access behind the existing API authority.

## Product truth and publication rules

Every article and public claim must distinguish:
1. **Verified implementation:** supported by current code/API behavior and tests.
2. **Configured capability:** code exists but requires tenant setup, entitlement, provider credentials or feature activation.
3. **Planned/catalogue scope:** present in the product taxonomy but not yet accepted as production behavior.

Do not publish unsupported claims about corporate registration, certifications, regulatory approval, uptime, customer count, provider partnership, production readiness or service guarantees. Do not publish secrets, customer records, patient information, payroll details or internal recovery instructions.

## Source map

- Company positioning and values: `apps/web/src/routes/about.tsx`
- Published service lines and solutions: `apps/web/src/lib/site.ts`
- Platform architecture and deployment principles: `README.md`
- Canonical 22-module workspace registry: `apps/api/app/core/module_registry.py`
- 75-category master feature register: `apps/api/app/modules/catalog.json`
- Workspace module behavior: `docs/WORKSPACE_MODULES.md`
- Detailed module evidence: `apps/api/docs/*.md` and `docs/INDUSTRY_PLATFORM_WORKFLOWS.md`

## Review owner

The company owner or designated product/communications approver must verify corporate and marketing statements. Product owners must verify implementation statements. Root Superadmin approves audience, security classification and publication in the Documentation Centre.
