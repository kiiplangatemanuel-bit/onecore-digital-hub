# OneCore Solutions Platform — Completion and Acceptance Status

**Working branch:** `feat/university-management-system-completion`  
**Base:** `feat/onecore-solutions-platform-completion` (ultimately based on `main`)  
**Date:** 16 December 2026

This status distinguishes implemented increments from incomplete or unverified product requirements. It is not a declaration that every module is production complete.

## Delivered in the current branch

### Public company website and catalogue
- Reposition the public company as **OneCore Solutions Ltd**, an integrated business-solutions and technology delivery company.
- Add AppKings-inspired information architecture: industry entry points, a flagship university solution section, grouped products/services, a searchable catalogue, delivery approach and tenant-brand proposition.
- Group the catalogue into industry solutions, business operations and technology services.
- Keep detailed product pages and business-need solution pages connected to the central catalogue.
- Preserve the real CMS content slots for testimonials, awards and articles; do not invent client logos, awards or testimonials.

### Client onboarding and provisioning
- Add a Root Superadmin-only onboarding form to the existing Organizations administration panel.
- Use the existing `POST /api/v1/admin/platform/organizations` API and its server-side Root Superadmin/MFA authorization.
- Support organisation identity, owner email, industry, country, currency, IANA timezone, optional initial branch and a required administrative reason.
- Show a one-time owner invitation token only after successful provisioning. Existing accounts are assigned by the API; new owners receive a hashed, expiring invitation.
- Keep company verification, subscription/payment activation, product entitlements and custom-domain/TLS activation as separate governed steps.

### White-label customer experience
- Preserve the single shared frontend, API, database, identity, MFA, membership, role, permission and entitlement architecture.
- Add tenant-admin controls for brand settings, website page authoring/publishing, custom-domain requests, TXT verification and primary-domain selection.
- Load the safe public brand profile on customer-owned domains and apply the organisation logo, name, colours and favicon to login/authentication and shared workspace shells.
- Remove platform marketing navigation and platform-branded AI assistant from customer-owned domains.
- Restrict customer domains to the organisation's public site, authentication, account, support, files and workspace routes; do not expose OneCore marketing or platform administration there.
- Use only the small fixed customer footer attribution **Powered by OneCore**. Tenant settings cannot replace it.
- Resolve the authenticated organisation from the verified request Origin and require active membership before loading tenant-scoped workspace data.

### University examinations increment
- Add tenant- and branch-scoped examination, candidate registration, assessment, mark and published-result models.
- Add Alembic revision `0170_education_examinations` after the current education finance and curriculum-author revisions, with PostgreSQL ENABLE/FORCE RLS and tenant/branch policies.
- Add exam scheduling, registration windows, student self-registration, registry registration and reasoned eligibility overrides.
- Evaluate eligibility from active student status, registered unit and attendance threshold.
- Add lecturer-assigned assessment components, mark entry, independent moderation, rejection/reopen/correction and registry-controlled result publication.
- Prevent a marker from moderating their own marks, approving assessments containing their marks or publishing results for an examination they marked.
- Expose exam registration, eligibility, assessments, marking, moderation and results in the existing Education workspace.

## Existing platform capabilities retained

### University Management
The repository already contains higher-education APIs and models for departments, programmes, admissions, student profiles, academic years, semesters, units, curricula, prerequisites, lecturer assignments, course registration, attendance and progression. Education finance includes fee structures, student billing, payment verification/posting, receipts, statements and shared accounting/M-Pesa integration.

### Healthcare
The repository contains patient registration, appointments, encounters, clinical orders, admissions/wards, billing, pharmacy and laboratory workflows, plus patient-level access grants, consent and audit controls.

### SACCO / Microfinance
The repository contains member/KYC onboarding, savings/share ledger foundations, loan origination, guarantor/collateral, disbursement and repayment evidence, and arrears reporting.

### Enterprise and shared platform
The repository retains finance/accounting, HR/payroll, procurement, inventory, POS, CRM, documents, workflows, reporting, notifications, developer/API and shared integration capabilities. They remain modules of the same platform, not separate client deployments or identity stores.

## University Management System — current implementation increment

The university-priority increment adds typed student service requests, department-owned approval queues, departmental/graduation clearance, graduation eligibility, independent application and award approvals, and issued transcript snapshots. It reuses existing OneCore users/memberships, education student/programme/department records, published examination results and the posted Accounting receivables ledger.

- Department heads are assigned through an existing active OneCore membership; only the assigned head or registry authority can decide that department's requests and clearances.
- Student requests and graduation applications are self-service and limited to the authenticated student's linked education record.
- Graduation eligibility checks published passed-unit credits against programme credits, posted student receivables, and all required graduation clearances.
- Graduation application approval and award approval are separate maker/checker steps. The student is marked graduated only after independent award approval.
- Transcripts are issued only for an awarded application, carry an academic snapshot and unique serial number, and are visible only to the linked student or authorised registry staff.
- Four university workspace areas are exposed through the existing role-/entitlement-driven Education Management workspace: student services and transcript self-service; lecturer academic delivery and assessment; registry admissions/examinations/clearance/graduation; and finance fee structures, billing, receipts and student statements.
- Migration `0171_education_student_lifecycle` adds tenant RLS, restrictive branch RLS and runtime grants for lifecycle tables. Department-head assignment extends the existing department record; no separate identity or finance ledger is introduced.

**Validation state:** API contract and migration tests have been added. Hosted GitHub Actions have not provided usable runner execution evidence for the latest branch commit; frontend build, API test execution, migration round-trip, PostgreSQL tenant-isolation tests and end-to-end portal acceptance remain release gates. This increment is not production accepted and must not be described as complete until those gates pass.

## Remaining gaps — do not mark complete yet

### University
- Dedicated, fully accepted student, lecturer, registry and finance portals with role-appropriate dashboards, workflows and end-to-end tests.
- Student service requests/cases, ownership, SLAs and resolution.
- Departmental and graduation clearance with auditable maker/checker approvals.
- Transcript issuance, transcript policy, result amendments, supplementary/special examinations and institution-specific grading rules.
- Complete admissions-to-graduation UAT, including negative cross-tenant and cross-branch tests.

### Healthcare
- Full clinical safety and governance acceptance, consent, encryption/key management, retention, break-glass review, backups, penetration testing and regulated provider integrations.
- Clinical/legal governance and customer UAT before production claims.

### SACCO / Microfinance
- Savings product terms, effective dating, independent approvals and interest calculations.
- Share redemption/member exit and accounting settlement.
- Balanced savings/share general-ledger journals, cashbook and bank reconciliation.
- Loan interest/penalty accrual, collections, restructuring, write-offs and reversals.
- Dividends, groups/chama governance, meetings/voting and member self-service.
- Portfolio/risk controls and provider settlement acceptance.

### Commercial onboarding and domains
- Full registration-to-payment-to-provisioning-to-first-operation acceptance.
- Subscription, pricing, payment confirmation and entitlement lifecycle.
- Automated Vercel project domain attachment only after an approved integration and project credentials are configured. TXT ownership alone does not activate TLS.
- Validate the full customer-host login and authenticated workspace flow on a staging domain.

## Verification and release gates

- Added frontend tests for catalogue search and tenant host/route rules; added examination action and API/migration tests.
- GitHub Actions runs on this branch have failed before executing their job steps. Therefore frontend build, lint, type-check, backend tests, migration round-trip, PostgreSQL RLS and end-to-end UAT remain unverified.
- The root `src/` tree is canonical and `apps/web/` is the Vercel mirror. The canonical sync workflow has not completed on a hosted runner in this branch.
- Do not merge or deploy until CI runs on actual hosted runners and all applicable checks pass.
- No production database migration, DNS change, payment, domain activation or deployment was performed by this branch.
