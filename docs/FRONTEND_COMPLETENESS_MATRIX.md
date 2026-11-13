# Frontend completeness matrix

This matrix distinguishes real, connected operations from remaining work. A route or successful build alone does not mean a module is complete. Every finished feature must use a verified backend contract, real persistence, tenant/branch/role enforcement, validation, and tested loading, empty, error and success states.

## Customer and business workspaces

| Area | Connected in the current implementation branch | Remaining implementation |
|---|---|---|
| CRM | Contacts read/create; leads and activities read; lead-stage update; activity completion; CRM templates read | Accounts, quotes, sales orders, campaign editing/dispatch, attribution and full pipeline analytics |
| Billing | Invoice list; submit/approve/reject/post lifecycle; invoice payment posting; credit-note and refund reads; refund posting against posted credit notes; tenant-scoped subscription plan and subscription lifecycle records | Invoice/credit-note creation forms, payment account picker, subscription plans and recurring billing, external payment execution and provider settlement feeds |
| Finance | Accounts, posted journals, trial balance, bank statements and FX rates read | Journal entry form, financial statement views, budget create/approve/performance, bank statement import/matching/reconciliation, FX posting/revaluation/settlement forms and fiscal close |
| HR and payroll | Employee read; leave request read and approve/reject; attendance read and approve/reject; payroll run read/submit/approve; payment batch and statutory batch reads | Employee create/update/status UI, leave request form, attendance entry, payroll preparation, payslips, payment batch creation/approval/settlement, statutory batch preparation/approval/payment and bank statement resolution |
| Inventory | Product read/create; stock ledger; warehouses; transfers; reservations; stocktakes; valuation; transfer dispatch/receive; stocktake approval | Warehouse/product editing, stock movement and batch receipt/issue, reservation create/consume/release, stocktake creation, replenishment and cost-price adjustment |
| Procurement | Supplier/order/receipt/settlement/requisition reads; requisition submit/approve; supplier accounting reconciliation read | Requisition creation, RFQ/quote lifecycle, order approval detail, goods receipt inspection, supplier invoice matching/discrepancy resolution and settlement verification/remittance |
| POS | Current shift and operations report reads | Shift open, checkout/sale creation, payment capture/verification, returns/refunds, cash movements, shift close/review and device management |
| Reports and audit | Tenant-scoped audit read | Filtered reports, analytics, exports, saved reports and role-aware report builder |
| Support | Ticket read and public support form | Authenticated ticket creation, replies, attachments and full lifecycle actions |
| Files and documents | Backend module catalogue only; no registered tenant-scoped file upload/list/download API verified | Secure metadata model, storage adapter, signed upload/download, preview, versions, sharing, retention and access audit |
| Developer credentials | Organization-scoped API key list, issue (one-time secret display) and revoke | Usage detail and webhook management UI |
| Customer administration | Organization invitations can be created, listed and revoked with backend role and branch-scope validation; organization selection and branch read are available | Invitation token delivery automation, active membership listing, role changes, branch access administration and account lifecycle UI |
| Superadmin | Private route, platform overview and notice publishing exist | Full platform control plane, customer administration, guarded operational tools, MFA enforcement, granular permissions and audited actions |

## Industry workspaces

| Industry | Connected in the current implementation branch | Remaining implementation |
|---|---|---|
| School management | Dashboard, classes, learners and assessments read; applicant admission and assessment publication actions | Admission creation, marks entry/moderation, attendance registers, fee charges/payments/allocation, report cards, guardian/teacher/staff portals and reconciliation |
| Hospital operations | Ward listing; backend has admissions, beds, occupancy, nursing, doctor orders, invoices/payments, insurance, emergency, theatre, procedures and clinical documents | Branch-aware patient/admission/care workflows, billing, insurance and privacy monitoring UI. PHI must remain encrypted and role-checked by the backend |
| Pharmacy | Medicine, batch and prescription reads; backend has receiving, quarantine/recall, dispensing, refill, returns and replenishment | Batch receiving/adjustment, prescription issue/dispense, returns/disposition, replenishment and controlled medicine workflows |
| Laboratory | Test catalogue, orders and critical alert reads; start-processing action; backend has sample custody, results, validation, delivery and alert acknowledgement | Panel management, sample intake/custody, result entry/validation, instrument QC/calibration, critical alert acknowledgement and delivery |
| SACCO and microfinance | Member, loan product and loan application reads; backend has KYC review, savings/share ledger, guarantors, collateral, assessment, decisions, disbursement and repayment verification | KYC review, member transactions and withdrawal approval, guarantor/collateral verification, credit assessment/decision, disbursement and repayment workflows |
| Property, hotel, restaurant and services | No dedicated operational API contract has been verified in the registered backend routers | Build tenant/branch-scoped models, migrations, API routes, permissions, audit events and tests before exposing operational frontend actions |

## Backend capability gaps requiring dedicated implementation

- **Subscriptions/licensing:** tenant-scoped plan and subscription lifecycle records exist under `/api/v1/platform/programme/subscriptions/*`; the UI now exposes plan/subscription creation and guarded lifecycle transitions. These records do not yet implement recurring billing, proration, dunning, entitlement enforcement, cancellation fees or payment-provider linkage.
- **Files/document management:** the secure files module is catalogued, but upload/list/download/version/share APIs and storage configuration were not found in the registered routers.
- **Customer administration:** invitation create/list/revoke APIs exist and the invitation screen exposes role and branch-scope controls. Full active membership listing, role changes and branch reassignment still need dedicated APIs and UI.
- **Developer credentials:** organization-scoped key create/list/revoke APIs are exposed; creation displays the secret once. Usage detail and webhook lifecycle UI remain outstanding.
- **Platform administration:** keep Superadmin out of public navigation. Full control-plane functions must use platform-admin dependencies, MFA, least privilege and immutable audit events.
- **Payments:** invoice payment and refund operations post to the accounting ledger. They do not, by themselves, represent an external payment-provider execution or automatic settlement feed. M-Pesa/provider execution must only be shown when its configured provider workflow is available and verified.

## AI capability status

The OneCore AI workspace consumes the backend capability response. Current support includes authenticated text chat, summarize/explain/analyze/draft/code tasks, multilingual prompts, user/organization-scoped sessions, usage metering and bounded PDF/XLSX/CSV/TXT/Markdown analysis. Voice, image generation/understanding, agents/tool execution, human-approved transactional actions and private deployment remain unavailable until implemented and reported as enabled by the backend.

## Release gate

A module may be marked complete only when:

1. Every visible action maps to a verified backend operation; unavailable operations are not represented as working controls.
2. Real tenant data is shown; no demonstration records or simulated success are used.
3. Request schemas, business rules, approval sequencing and idempotency match the backend.
4. Authentication, tenant, branch and role checks are enforced and tested server-side.
5. Loading, empty, validation, success, network failure and permission-denied states are covered.
6. Keyboard, screen-reader, mobile and desktop behavior preserve the existing design identity.
7. Unit/contract tests, production build, API integration tests and post-deploy smoke tests pass.
8. Provider configuration and deployment environment are verified; secrets remain server-side.
