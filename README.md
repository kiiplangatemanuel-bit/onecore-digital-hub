# OneCore Digital Hub

OneCore is a unified, role-driven, multi-tenant business ecosystem operated through one canonical domain:

**https://onecore.co.ke**

## Non-negotiable architecture

- One cohesive web application, one shared identity/session/MFA foundation, one API and one production database.
- `onecore.co.ke` remains the canonical OneCore platform entry point.
- Existing organisations may attach verified customer-owned domains to the same Vercel frontend deployment: public marketing hostnames (for example `www.nexus.com`) and staff workspace hostnames (for example `staff.nexus.com`).
- Custom hostnames are aliases into the same application, not separate portals, deployments, APIs, tenants or databases. Host-to-tenant resolution is permitted only for verified, active, TLS-ready `custom_domains` records.
- Never create a second staff identity, organization, role catalogue, membership, permission set or subscription for a branded hostname.
- Use one shared identity, session, MFA and authorization foundation.
- Render navigation and available modules from the signed-in user's organization, branch, role, granular permissions, subscription and module entitlements.
- Enforce every permission and tenant boundary in the backend. Hiding a route or navigation item is never a security control.
- Keep one frontend deployment and one API/backend deployment. Customer-owned domains must be attached to that same frontend project; the existing Render API and production database remain authoritative.
- Staff sign-in on a verified organization hostname uses the existing OneCore login, MFA, membership, branch, role, permission and subscription checks. The verified host may select its owning organization, but must never override a user's membership or branch authorization.
- For customer-owned domains, public and authenticated branded pages display only the required footer attribution: `Powered by OneCore Technologies Ltd`. Do not add OneCore header logos, promotional banners or other platform branding to those customer-branded experiences.

## Canonical URL map

| Experience | Path |
|---|---|
| Corporate website | `/` |
| Products and services | `/products` |
| Solutions | `/solutions` |
| Pricing | `/pricing` |
| Customer sign-in | `/login` |
| Registration | `/register` |
| Password recovery | `/forgot-password`, `/reset-password` |
| Unified customer workspace | `/app` and `/app/*` |
| Platform administrator sign-in | `/admin/login` |
| Platform administration | `/admin` |
| Support centre | `/support` and `/support/*` |
| System status | `/status` and `/status/*` |
| Developer resources | `/developers` and `/developers/*` |
| Documentation | `/docs` and `/docs/*` |
| Partners | `/partners` |
| Trust and security | `/trust` |
| Community and events | `/community`, `/events` |
| Careers and company information | `/careers`, `/about` |
| Private files | `/files` and `/files/*` |
| API | `/api/v1/*` |

The administrator route is not shown in public navigation, public search, footer links or public sitemaps. The legacy `/superadmin` path may be retained temporarily for compatibility, but `/admin/login` and `/admin` are the canonical paths. Both paths must remain protected by server-side authorization.

## One identity, role-driven workspace

A user signs in once, selects an organization or workspace they are authorized to access, and sees the modules allowed by their role and entitlements. Organization and branch context must accompany relevant API requests. Users who belong to multiple organizations can switch only among their authorized memberships.

Roles are assignable and composable, not separate applications. Platform roles include Root Superadmin, Platform Admin, Security Admin, Support Admin, Developer/API Admin, Operations and other delegated platform roles. Organization roles include owner, organization administrator, manager, department lead, accountant, HR officer, teacher, clinician, pharmacist, laboratory technician, cashier, employee, customer and member. Organizations may define custom roles with granular permissions.

## Functional module catalogue

The same workspace can expose the modules enabled for each organization:

- Core identity, organizations, branches, teams, roles, permissions, invitations and audit.
- CRM, customer lifecycle, sales pipeline, campaigns and automation.
- Finance and accounting: chart of accounts, journals, posting, statements, budgets, bank reconciliation, FX revaluation and settlement.
- Billing, invoicing, receivables, payables, subscriptions and payment reconciliation.
- HR and payroll: employee records, attendance, payroll preparation, statutory calculations, approvals, payslips and payment batches.
- Inventory, procurement, suppliers, requisitions, purchase orders, goods receiving and stock control.
- POS: tills, shifts, sales, returns, receipts, stock movement and settlement.
- School operations: admissions, students, classes, attendance, assessments, exams, fees and parent/student workflows.
- Hospital operations: patient registration, encounters, admissions, clinical workflows, billing and privacy controls.
- Pharmacy: prescriptions, dispensing, batch receiving, stock, expiry and traceability.
- Laboratory: test orders, samples, custody, results, validation and instrument quality control.
- SACCO and microfinance: members, KYC, savings, credit applications, loan lifecycle, repayments and dividends.
- Property: properties, units, tenants, leases, rent, maintenance and inspections.
- Hotel and hospitality: reservations, rooms, guest folios, housekeeping and service operations.
- Restaurant: menus, tables, orders, kitchen tickets, POS and settlement.
- Other industry workflows: assets, work orders, field operations, quality checks and configurable registers.
- Files and documents, notifications, workflow approvals, reports, analytics and OneCore AI.
- Developer/API tools: organization API credentials, scopes, rotation, revocation, webhooks and delivery logs.
- Platform governance: customer organizations, users, plans, subscriptions, payment reviews, notices, security and audit.

These are functional domains within one platform, not separate products that require separate logins or deployments.

## Cross-module business workflows

Use shared organization, user, customer, supplier, product, document and accounting references so events flow across modules. Examples:

- POS sale → stock movement → payment confirmation → invoice/tax workflow → accounting journal → analytics.
- Procurement approval → purchase order → goods receipt → inventory update → supplier payable.
- Attendance and approved payroll → payslip → payment batch → accounting posting.
- School fees collection → student account balance → receipt → finance ledger.
- Hospital encounter → prescription → pharmacy dispensing → stock decrement → patient billing.
- Laboratory order → specimen custody → validated result → patient record.
- SACCO loan approval → disbursement → repayment schedule → collections → ledger.
- Hotel reservation → room allocation → housekeeping → guest folio → checkout settlement.

Use idempotency, audit trails, explicit approval states and reconciliation. Never mark external provider payments, statutory filings or regulated decisions successful without the relevant provider response, configured credentials and required approval.

## Security and governance

- MFA for privileged roles, secure session lifecycle, login rate limiting and credential recovery.
- Server-side RBAC/permission checks on every protected endpoint.
- Tenant and branch isolation on reads, writes, exports, jobs and background workers.
- Maker/checker approvals for sensitive finance, payroll, credit, access and platform operations.
- Immutable or append-only audit events for privileged and financial actions.
- Encryption and least-privilege access for sensitive clinical, identity and KYC information.
- API key hashing, scoped credentials, rotation, revocation, webhook signature verification and delivery retry controls.
- No secret values in source control or browser bundles.
- Private workspace, admin and file routes must be noindex and absent from public navigation.

## Integrations

Provider integrations are enabled only when credentials, environment configuration and provider specifications are approved. Supported integration areas include M-Pesa, banks, KRA eTIMS, SHA/statutory workflows, email, SMS, WhatsApp, object storage, AI providers and external webhooks. A configured interface is not proof of live provider execution; report unavailable or unconfigured integrations honestly.

## Repository and deployment

- `src/` is the Lovable-managed frontend source. Do not hand-edit the mirrored `apps/web/` frontend.
- `apps/web/` is generated/synchronized from the root frontend for its single Vercel frontend deployment.
- `apps/api/` is the shared FastAPI backend deployed as one Render service.
- Keep domain modules within the modular-monolith boundaries; do not split them into independent portals or services without a demonstrated scaling or operational need.
- All browser API calls use the shared API client and existing backend contracts.
- Do not replace real API calls with mock dashboard data. Show loading, empty, error and not-connected states.
- Keep generated route trees generated by TanStack Router; add routes through source route files.
- Preserve working frontend, database, migration and API contracts unless a coordinated change is necessary.

## Verification and delivery

Before calling a change complete:

1. Run frontend lint, type checks, production build and route tests.
2. Run backend pytest and migration checks.
3. Verify `/health` and `/ready` against the deployed API.
4. Verify customer and privileged sign-in, including MFA challenge and recovery paths.
5. Verify an ordinary user receives 403 on platform administration APIs.
6. Verify organization and branch isolation across representative modules.
7. Verify real frontend-to-backend operations and cross-module events.
8. Confirm every browser-facing section uses the shared application routes on `onecore.co.ke` or an explicitly verified customer-owned hostname.
9. Confirm custom hostnames resolve through the same frontend deployment and existing tenant-safe API host resolver; no separate portal deployments or identity stores are introduced.
10. Report any provider integration that still requires credentials, approvals or external certification.

**Product principle:** OneCore is one connected platform. Roles determine access; entitlements determine available modules; workflows connect the modules; the same application and identity serve everyone across the canonical OneCore host and verified customer-owned domain aliases.
