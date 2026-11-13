# Frontend completeness matrix

This matrix prevents the frontend project from being declared complete based only on route presence or a successful build. The existing OneCore backend repository contains a broader module catalogue than the current Digital Hub frontend. Feature completion requires a working screen, verified API contract, real persistence, authorization, validation, loading/empty/error/success states and tests.

## Current Digital Hub coverage

| Area | Current state in this repository | Completion requirement |
|---|---|---|
| Public corporate website, products, solutions, pricing | Existing pages | Verify every CTA, form, responsive state and SEO metadata |
| Authentication, registration, verification, password recovery, MFA | Existing flows | End-to-end test against deployed API and email delivery |
| Customer workspace and organization selector | Existing | Add settings, organization lifecycle, memberships, invitations and permissions |
| CRM | Live contacts read/create; live leads and activities; lead stage transitions and activity completion; communication templates read | Accounts, quotes, sales orders, campaign editing/dispatch, attribution and full pipeline analytics workflows |
| Billing and invoices | Invoice read view | Plans, subscriptions, invoice lifecycle, payment execution, refunds and reconciliation |
| Finance and accounting | Chart-of-accounts read view | Journals, posting, trial balance, statements, budgets, FX and close workflows |
| HR and payroll | Employee read view | Employee lifecycle, attendance, leave, payroll runs, payslips, statutory returns and remittances |
| Inventory | Product read; product create | Update/archive, stock movements, reservations, transfers, counts and valuation |
| Procurement | Purchase orders, suppliers, goods receipts, supplier settlements, requisitions and accounting reconciliation reads; requisition submit/approve actions | RFQ/quote management, invoice discrepancy resolution, goods receipt inspection and supplier settlement verification UI remain to be completed | Supplier/requisition/RFQ create, approvals, receipt inspection, invoice matching, settlement verification and remittance |
| POS | Current shift and operations report reads; existing backend provides cash movements, close/review, settlement verification and returns | Checkout/sale entry and shift cash/reconciliation forms remain to be completed | Open/close shift, checkout, payment, returns, cash controls, device management and reconciliation |
| Reports and audit | Audit read view | Filtered reports, analytics, exports, saved reports and access controls |
| Support | Ticket read view / public support form | Authenticated ticket creation, replies, attachments and lifecycle actions |
| Files and documents | Not yet implemented as a workspace | Upload, list, preview, download, versioning, sharing, retention and access audit |
| Developer API keys and webhooks | Public developer information only | Authenticated key issue/list/rotate/revoke and webhook endpoint/delivery management |
| Customer administration | Organization selection only | User invites, memberships, role changes, branch access and audit trail |
| Superadmin | Private overview and notice publishing only | Full platform administration after backend scaffold is replaced by audited services |
| OneCore AI | Implemented in PR #5 against verified AI endpoints | See AI capability section below |
| School management | Dashboard, classes, learners and assessments reads; learner admission and assessment publication actions | Admissions creation, marks entry, attendance registers, fees, report cards, guardian/teacher/staff workflows and reconciliation UI remain to be completed | Learner/class CRUD, attendance, assessments, exam scheduling, fees, report cards, guardian/teacher/staff workflows and reconciliation |\n| Hospital operations | Ward listing; backend has admissions, beds, occupancy, care, doctor orders, billing, insurance, emergency, theatre and clinical document workflows | Branch-aware clinical workflow UI remains to be implemented; protected PHI views must retain backend access checks | Admissions, beds, patient care, nursing, doctor orders, billing, insurance, pharmacy/lab integration and privacy workflows |\n| Pharmacy | Medicine catalogue, batches and prescription reads; backend supports receiving, quarantine/recall, dispense, refill, returns and replenishment | Pharmacy batch/prescription write workflows remain to be implemented | Batch receiving, expiry/recall, prescriptions, dispensing, returns, replenishment and controlled medicine workflows |\n| Laboratory | Test catalogue, orders and critical alert reads; backend supports processing, sample custody, results, validation, delivery and alert acknowledgement | Sample/results/validation/acknowledgement workflow UI remains to be implemented | Panels, orders, sample custody, results, validation, instruments and critical alerts |\n| SACCO/microfinance | Member, loan product and loan application reads; backend supports KYC review, savings/share transactions, guarantors, collateral, assessment, decisions, disbursement and repayment verification | Full member ledger and credit lifecycle UI remains to be implemented | KYC review, savings/share ledger, withdrawal approvals, loan products/applications, guarantors, collateral, disbursements and repayments |

## Additional backend module catalogue requiring frontend integration

The existing OneCore backend/frontend catalogue also includes campaign automation, sales forecasting, school management, school administration portal, hospital operations, hospital portal, healthcare privacy, pharmacy/laboratory, finance portal, HR portal, property management, hotel management, restaurant operations, services operations, SACCO/microfinance, SACCO loans, content management, media library, SEO, integrations, analytics, subscriptions, security/access, operations centre, platform control plane and organization domains.

These must be brought into the single Digital Hub route system as their own module experiences or clearly grouped workflows. Reuse the existing backend contracts and workflow implementations; do not iframe or link users to independent portal domains. Clinical, payroll, financial and member data require particularly strict role, tenant and branch checks.

## OneCore AI capability status

The Digital Hub AI workspace consumes the backend's `/api/v1/ai/status` capability response. The current backend implementation supports authenticated text chat, summarize/explain/analyze/draft/code tasks, multilingual prompts, per-user conversation history, usage metering and bounded PDF/XLSX/CSV/TXT/Markdown document analysis.

The backend currently reports the following as unavailable: voice/speech, image generation, image understanding, agents/tool execution, human-approved transactional actions and private deployment. These are not to be represented as completed frontend features. They require backend providers/endpoints, policy controls, authorization, tenant isolation, approval UX, audit events and tests before activation.

## Release gate

A module may be marked complete only when:
1. Every visible action is wired to a verified backend operation or is explicitly disabled with a reason.
2. Real records are shown; no hardcoded/demo data is presented as live.
3. Create/read/update/delete or workflow actions match the backend's supported operations and validation schemas.
4. Authentication, tenant, branch and role permissions are tested server-side.
5. Loading, empty, validation, success, network failure and permission-denied states are covered.
6. Keyboard, screen-reader, mobile and desktop behavior are tested without changing the established visual identity.
7. Unit/contract tests, production build, API integration tests and post-deploy smoke tests pass.
8. Deployment environment variables and backend provider/integration configuration are verified; secrets remain server-side.
