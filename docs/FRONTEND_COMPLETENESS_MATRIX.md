# Frontend completeness matrix

This matrix distinguishes connected features from remaining work. A route or successful build alone does not mean a module is complete. Every finished feature must use a verified backend contract, real persistence, tenant/branch/role enforcement, validation, and tested loading, empty, error and success states.

## Customer and business workspaces

| Area | Connected in this implementation branch | Remaining implementation |
|---|---|---|
| CRM | Contacts read/create; leads and activities read; lead-stage update; activity completion; CRM templates read | Accounts, quotes, sales orders, campaign editing/dispatch, attribution and full pipeline analytics |
| Billing and subscriptions | Invoice read and approval/post lifecycle; invoice payment posting; credit-note/refund reads and refund posting; subscription plans read, subscription start/cancel, payment-reference submission and history | Invoice/credit-note creation forms, external payment execution, automated M-Pesa/card/bank settlement, recurring mandates, proration, dunning and centralized entitlement enforcement |
| Finance | Live chart of accounts, posted journal listing and balanced journal posting; profit-and-loss and balance-sheet reports; bank statement import with structured transaction lines; statement detail, candidate ledger-line matching and reconciliation; multi-line budget creation, approval and performance lookup; FX rate management, guided FX revaluation and settlement journals | Bank statement matching suggestions by reference/amount (currently selectable candidate ledger lines with server-side exact validation), budget listing/amendment/approval history, FX position discovery from source subledgers, fiscal-period close UI, statement export/consolidation and reconciliation sign-off |
| HR and payroll | Employee lifecycle, leave request and attendance workflows; monthly payroll preparation and maker-checker approval; payslip reads with browser print/save-to-PDF; payroll accounting mapping and accrual journals; payment batches and guided per-run external confirmation/settlement; statutory batches, employee-level return schedule export, guided payment confirmation and liability settlement journal; structured payroll bank statement import with exact auto-match and manual exception resolution | Employee update and compensation changes, payroll rule-set administration and statutory rate sign-off, provider-initiated bank/M-Pesa transfers, direct KRA/NSSF/SHA filing and authority acknowledgements, server-generated signed PDF payslips, payment provider callbacks and automated bank feed ingestion |
| Inventory | Product read/create; stock ledger; warehouses; transfers; reservations; stocktakes; valuation; transfer dispatch/receive; stocktake approval | Warehouse/product editing, stock movement and batch receipt/issue, reservation create/consume/release, stocktake creation, replenishment and cost-price adjustment |
| Procurement | Supplier/order/receipt/settlement/requisition reads; requisition submit/approve; supplier accounting reconciliation and supplier statement reads | Requisition creation, RFQ/quote lifecycle, order approval detail, goods receipt inspection, supplier invoice matching/discrepancy resolution and settlement verification/remittance |
| POS | Current shift, operations report and POS sale/tender reads | Shift open, checkout/sale creation, payment capture/verification, returns/refunds, cash movements, shift close/review and device management |
| Reports and audit | Tenant-scoped audit read | Filtered reports, analytics, exports, saved reports and role-aware report builder |
| Support | Ticket read and public support form | Authenticated ticket creation, replies, attachments and full lifecycle actions |
| Files and documents | Tenant-scoped file/folder listing, folder creation, 20 MB multipart upload, malware-scan result, download, delete, immutable version listing/upload/download, expiring limited-download shares and share revocation | Rename/move UI, search/filter controls, preview, retention/legal hold, classification administration and end-to-end restore/retention testing |
| Developer credentials | Organization-scoped API key list, issue (one-time secret display) and revoke | Usage detail and webhook management UI |
| Customer administration | Organization invitations create/list/revoke; active member listing; role, branch-scope and active-membership updates | Invitation email delivery automation, advanced branch administration and account recovery/lifecycle UI |
| Superadmin | Private route with protected overview, organization/user status controls, subscription plans, subscription payment verification, subscription overview, platform audit and notice publishing | Full CMS/operations control plane, maintenance/release management, emergency rollback, high-risk dual approval and broader security governance |

## Industry workspaces

| Industry | Connected in this implementation branch | Remaining implementation |
|---|---|---|
| School management | Dashboard, classes, learners and assessments read; applicant admission and assessment publication actions | Admission creation, marks entry/moderation, attendance registers, fee charges/payments/allocation, report cards, guardian/teacher/staff portals and reconciliation |
| Hospital operations | Ward listing; backend has admissions, beds, occupancy, nursing, doctor orders, invoices/payments, insurance, emergency, theatre, procedures and clinical documents | Branch-aware patient/admission/care workflows, billing, insurance and privacy monitoring UI. PHI must remain encrypted and role-checked by the backend |
| Pharmacy | Medicine, batch and prescription reads; backend has receiving, quarantine/recall, dispensing, refill, returns and replenishment | Batch receiving/adjustment, prescription issue/dispense, returns/disposition, replenishment and controlled medicine workflows |
| Laboratory | Test catalogue, orders and critical alert reads; start-processing action; backend has sample custody, results, validation, delivery and alert acknowledgement | Panel management, sample intake/custody, result entry/validation, instrument QC/calibration, critical alert acknowledgement and delivery |
| SACCO and microfinance | Member, loan product and loan application reads; backend has KYC review, savings/share ledger, guarantors, collateral, assessment, decisions, disbursement and repayment verification | KYC review, member transactions and withdrawal approval, guarantor/collateral verification, credit assessment/decision, disbursement and repayment workflows |
| Property, hotel, restaurant and services | Catalogue/scaffold specifications only; no dedicated operational API contracts and domain permissions have been verified | Build tenant/branch-scoped domain models, migrations, APIs, permissions, audit events, operational workflows and tests before exposing actions |

## Backend dependencies and release conditions

- Backend PR #138 adds dedicated subscription billing, private files, organization-member management, POS sales listing, supplier statement listing and protected platform-admin APIs. This frontend branch is intentionally integrated against those contracts. The backend PR is still open; merge and deploy it before enabling these frontend screens in production.
- Subscription payments: the customer submits an external payment reference. A platform administrator verifies or rejects it. The backend does not initiate an M-Pesa STK push or recurring card charge. Automatic renewal remains disabled until a mandate exists; plan entitlements are stored but not yet enforced centrally.
- Private files: uploads fail closed unless private S3-compatible object storage and ClamAV scanning are configured. Required backend settings include INTEGRATION_OBJECT_STORAGE_ENABLED, S3_ENDPOINT_URL, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_BUCKET, S3_REGION, SUPPORT_ATTACHMENT_SCANNING_ENABLED, CLAMAV_HOST and scanner port/timeout. Do not expose the bucket publicly.
- Customer administration: member changes are restricted to organization administrators by the backend; the backend prevents removing/demoting the last active organization administrator and validates branch scope.
- Developer credentials: key issuance returns the secret once; store it in a secret manager. The frontend does not persist or re-display the secret.
- Platform administration: Superadmin remains absent from public navigation. The backend requires platform-admin authorization; user suspension invalidates existing access tokens and protects root Superadmin accounts.
- Payments and reconciliation: invoice payment/refund operations post to the accounting ledger; subscription payment references require platform verification. Neither should be represented as an automatically executed provider transaction unless the provider adapter and settlement feed are configured and verified.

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
