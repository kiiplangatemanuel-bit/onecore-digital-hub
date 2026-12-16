# OneCore Solutions Platform — Completion and Acceptance Status

**Working branch:** `feat/onecore-solutions-platform-completion`  
**Baseline:** `main` at `81cb09ca9a33685be33dd4e9ca83145efa8180fb`  
**Date:** 16 December 2026

This document records the scope implemented in this change and distinguishes it from work that remains unimplemented or unverified. It is intentionally not a blanket production-readiness declaration.

## Included in this change

### Corporate website and catalogue
- Repositioned the homepage around OneCore as a solutions and delivery company: strategy, software, integrations and ongoing operations.
- Replaced the outdated fixed category count with a portfolio-oriented heading.
- Expanded Education Management to describe both K–12 and higher-education workflows, including programmes, semesters, unit registration, lecturer assignments, examinations, fee structures and student services.
- Expanded Healthcare Management messaging to cover consent-aware encounters, admissions, wards/beds, pharmacy, laboratory, discharge and patient-level access controls.
- Expanded Financial Institutions/SACCO messaging to distinguish implemented lending/savings foundations from planned capabilities.
- Added catalogue search coverage for university, healthcare and SACCO terms.

### Client onboarding and tenant provisioning
- Added a Root Superadmin-only onboarding form to the existing Organizations administration panel.
- The form uses the existing `POST /api/v1/admin/platform/organizations` API and its server-side Root Superadmin/MFA authorization.
- Supports organisation identity, owner email, industry, country, currency, IANA timezone, optional initial branch and a required administrative reason.
- Shows the returned one-time owner invitation token only after successful provisioning. Existing accounts are assigned by the API; new owners receive a hashed, expiring invitation.
- Keeps company verification, subscription/payment activation, product entitlements and custom-domain/TLS activation as separate governed steps. The UI does not imply that creating a tenant completes those commercial or deployment steps.
- Links to the existing white-label/domain administration page.

### White-label attribution
- Customer-hosted public websites now render the required fixed footer attribution: **Powered by OneCore Technologies Ltd**.
- The tenant-provided attribution field is not used to replace the required text.

## Existing capabilities confirmed and reused

### University Management
The current repository already contains separate higher-education APIs and models for:
- Departments, programmes, admissions, protected admission evidence and student profiles linked to OneCore identities.
- Academic years, semesters, units, curricula, prerequisites, lecturer assignments, course registration, attendance and progression.
- Approved fee structures, student billing, payment verification/posting, receipts, statements and shared accounting/M-Pesa integration.

These are existing capabilities on `main`, not newly completed by this change. They must continue to be validated through the relevant API and PostgreSQL acceptance tests.

### Healthcare
The repository contains hospital patient, appointment, encounter, clinical order, admission/ward/billing workflows, pharmacy and laboratory workflows, plus patient-level access grants, consent and audit controls. Healthcare privacy documentation still lists production governance, security and provider acceptance requirements.

### SACCO
The current SACCO implementation includes member/KYC onboarding, savings/share ledger foundations, loan origination, guarantor/collateral, staff-reviewed disbursement evidence, repayment evidence and arrears reporting. The repository's Stage 24 acceptance remains **OPEN**.

## Remaining product gaps — do not mark complete yet

### University
The higher-education API still needs typed and tested workflows for:
- Examination candidate registration/eligibility, supplementary and special examinations, marks approval/publication policy and transcript issuance.
- Student service requests/cases, ownership, SLAs and resolution.
- Departmental and graduation clearance with auditable maker/checker approvals.
- Dedicated registrar, lecturer and student experiences that expose the appropriate existing APIs and enforce role/branch ownership.
- Full admissions-to-graduation end-to-end acceptance, including negative cross-tenant and cross-branch tests.

The current generic workspace resources do not by themselves prove these missing domains are implemented.

### Healthcare
- Complete production acceptance for clinical safety, consent, encryption/key management, retention, break-glass review, backups, penetration testing and regulated provider integrations.
- Clinical/legal governance and customer UAT before any production claims.

### SACCO / Microfinance
The open Stage 24 scope includes:
- Savings product terms, effective dating, independent approvals and interest calculations.
- Share redemption/member exit and accounting settlement.
- Balanced savings/share general-ledger journals, cashbook and bank reconciliation.
- Loan interest/penalty accrual, collections, restructuring, write-offs and reversals.
- Dividends, groups/chama governance, meetings/voting and member self-service.
- Portfolio/risk controls, accounting reconciliation and provider settlement acceptance.

### Commercial onboarding and domains
- Complete the registration-to-payment-to-provisioning-to-first-operation end-to-end acceptance.
- Complete plan selection, pricing, subscriptions, entitlement lifecycle, verification and recoverable invitation delivery.
- Automate Vercel project domain attachment only after a managed integration and project credentials are configured; TXT ownership alone does not activate TLS.
- Validate the full tenant-host login and authenticated workspace flow on a staging domain.

## Verification and release gates

- Frontend tests were extended for the public catalogue search.
- No local checkout/runtime was available through the connected GitHub interface, so this change has **not** been locally linted, type-checked, built or tested in this session.
- Opening the pull request should trigger the repository's frontend CI workflow. The backend CI workflow is path-filtered and will not run for frontend-only changes.
- Do not merge or deploy until the applicable GitHub Actions jobs execute on real hosted runners and pass. Existing repository status notes report prior runner-allocation failures; a queued or runnerless job is not a test pass.
- No production database, migration, provider credential, payment, tenant record or deployment was changed by this work.
