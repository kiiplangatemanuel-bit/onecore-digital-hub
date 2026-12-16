# OneCore customer workspace module coverage

All workspace modules use the authenticated API client and the selected `X-Organization-ID`. Backend membership, role, branch and tenant checks remain authoritative. Empty/error responses are displayed as returned; the frontend does not substitute sample rows.

## Workspace routes

- `/app/billing`: subscription plans/current subscriptions/payment references, invoices, invoice approval/post/cancel/payment, aging.
- `/app/finance`: chart of accounts, journals, trial balance, statements, cash flow, FX rates/postings/revaluations, bank statements and fiscal periods.
- `/app/hr`: employees, leave, attendance, payroll rules/runs, payment batches and statutory remittance batches with submit/approve and bank-statement-evidence-backed remittance actions.
- `/app/crm`: contacts, leads/stages, activities, quotes/issue/accept/conversion, orders, campaigns and forecast.
- `/app/inventory`: products, stock ledger movements, warehouse transfers, reservations and consumption/release, batch receipt/issue, stocktakes with approval, replenishment, demand forecast, valuation, dashboard and alerts.
- `/app/pos`: catalog, cashier-owned shifts, server-priced checkout, payment allocations, returns/refunds, cash-in/cash-out/safe drops, cash-count close, independent shift review, reconciliation, customers, devices, offline sync and conflicts.
- `/app/procurement`: suppliers, requisitions and review, RFQ creation and supplier invitations, quotation comparison/award, purchase orders and tiered approvals, inspected goods receipts, supplier invoice matching and AP integration, returns/credit notes, settlements/remittance, supplier statements, delegations, supplier performance and accounting reconciliation.
- `/app/documents`: folders, private uploads, classification, downloads, shares, revoke, version history and version uploads.
- `/app/reports`: live audit, financial statements, invoice aging, cash flow, inventory valuation, POS operations, campaign ROI, forecast and supplier performance.
- `/app/developer`: organization API key issuance, usage and revocation.
- `/app/customer-admin`: organization profile and regional settings, subscription-entitled module activation (without a two-module cap), members/roles/branch scopes, invitations, branches and read-only tenant-scoped audit history. Module selection is validated again by the API against active subscription entitlements.
- `/app/support`: organization support tickets.
- `/app/school`: admissions, student and guardian records, classes, attendance, assessments, fees and timetables.
- `/app/hospital`: patient registration, appointments/triage, clinical encounters, clinical orders, admissions, wards/beds, billing and discharge.
- `/app/pharmacy`: medicine catalogue, prescriptions, validation/dispensing, batch/expiry controls, purchasing, stock and alerts.
- `/app/laboratory`: test catalogue, laboratory orders, specimen collection/accessioning, results validation/release, quality control and reports.
- `/app/sacco`: member onboarding/KYC, share capital, savings, deposits/withdrawals, loan assessment/approval/disbursement, repayments, dividends and reports.
- `/app/property`: properties/units, tenants, leases, rent invoices/collections, maintenance and inspections.
- `/app/hotel`: room inventory, reservations, guest check-in/out, housekeeping, folios/charges and occupancy reports.
- `/app/restaurant`: menu/recipe costing, tables, orders, kitchen tickets, reservations, stock/waste and shift close.
- `/app/industry`: configurable work orders, assets/maintenance, quality inspections, field activities and operations reporting.

The resource panel shows live API results and uses schema-driven guided forms for create and workflow actions, including repeatable line items and nested records. The backend validates each payload; placeholders such as record IDs, account IDs, branch IDs and payment references must be replaced with real values from the tenant.

## Platform administration

The manually accessed `/superadmin` route is not linked from public navigation and is marked noindex. The backend requires platform-admin authorization. It provides platform overview, organization status, user status, subscription plans, subscriptions, pending payment review, notices and audit records.

## Important operational requirements

1. Set `VITE_ONECORE_API_URL` to the actual production HTTPS API origin in the frontend hosting environment.
2. Set backend `CORS_ORIGINS` to the exact preview and production frontend origins.
3. Run Alembic migrations in the backend repository before deploying the new API.
4. Document upload requires server-side S3-compatible object storage and ClamAV scanning configuration. Uploads fail closed until both are ready.
5. Subscription payments are reference submissions requiring manual platform-admin verification. Automatic recurring charges and module-entitlement enforcement are not enabled yet.
6. Production deployment and real tenant/admin smoke tests remain pending until the API URL, storage/scanner settings and deployment workspace are confirmed.


## OneCore AI

The dedicated `/app/ai` interface is connected to the existing tenant-scoped AI gateway. It supports live provider status, saved conversation history, chat tasks (chat, summarize, explain, analyze, draft and code), multilingual prompts, usage totals, PDF/XLSX/CSV/TXT/Markdown upload analysis and conversation deletion. Provider credentials remain server-side. Capability flags such as voice, image generation, image understanding, autonomous tool execution and human-approved actions are shown as unavailable until the backend enables them. See [AI workspace integration](./AI_WORKSPACE.md).


## Inventory, procurement and POS workflow integration

The workspace exposes the existing tenant-scoped API workflows. Inventory movements are append-only and idempotent; transfer dispatch/receipt, reservation consume/release, batch controls and stocktake approval use backend workflow actions. Valuation and demand/warehouse reporting are read from live API endpoints.

Procurement RFQs create supplier invitations and product lines. Quote comparison is read from the RFQ comparison endpoint and award creates a draft purchase order that still requires the configured PO approval tiers. Supplier invoice creation validates PO identity, exact unit prices and accepted, non-returned, uninvoiced inspected receipt quantities. Integration to accounts payable is a separate explicit action. Supplier settlement verification and remittance are separate from provider payment initiation; M-Pesa supplier payout requires approved Daraja B2C credentials, public callbacks and provider UAT.

POS checkout posts to the server-side sync endpoint. The backend calculates catalogue prices and atomically records the sale, stock issues and payment tenders. Returns/refunds reference original sale lines; cash controls are recorded against a cashier shift and shift closure includes denomination counts, reconciliation and independent review. Provider-confirmed payment/refund outcomes must not be inferred from a submitted reference.

The current generic workspace resource editor still includes JSON payload editing for nested/multi-line operations. It is API-connected rather than mock-driven, but specialized guided multi-line forms and full API-backed register reads for every workflow are a separate frontend refinement. The backend remains authoritative for validation, permissions, branch scope, idempotency and state transitions.


## Industry workflow implementation and release boundary

The industry workspaces are first-party authenticated frontend modules under the single `/app/:module` route. They use the existing organization-scoped API client and selected organization header, render only live API responses, and provide guided payload forms for multi-line operations. The API route families currently wired by the frontend are:

- Education: `/education/*`
- Hospital: `/healthcare/*`
- Pharmacy: `/pharmacy/*`
- Laboratory: `/laboratory/*`
- SACCO: `/sacco/*`
- Property: `/property/*`
- Hotel: `/hospitality/*`
- Restaurant: `/restaurant/*`
- Other industries: `/industry/*`

These route families are frontend integration contracts, not proof that corresponding backend handlers or database migrations are deployed. Each action must be implemented and authorized server-side, tenant/branch scoped, validated, idempotent where it creates financial or inventory effects, and audited. Clinical data requires role-based access and access auditing; pharmacy dispensing must enforce prescription and batch/expiry rules; SACCO money movement and loan disbursement must post through the ledger with approval controls. The UI must not be treated as a substitute for clinical, financial, regulatory or statutory controls.

Developer API credentials remain in `/app/developer`; customer membership, invitations, roles, branches and domains remain in `/app/customer-admin`. Platform-wide governance is served at the manually accessed, noindex `/admin` route, entered through the shared MFA sign-in at `/admin/login`; both paths stay on `https://onecore.co.ke`. The legacy `/superadmin` route remains for compatibility. Platform authorization is checked by the backend. Do not expose the administrator sign-in URL in public navigation. The existing Superadmin area covers overview, organization/user status, subscriptions, subscription plans, pending payment review, notices and audit. Further platform-wide actions should be added only with explicit backend permissions, MFA/step-up authentication, reason capture and immutable audit events.

### Required backend and production gates

1. Implement and migrate the listed API route families in the authoritative backend repository; do not enable write actions against unimplemented endpoints.
2. Add role/permission matrices for school registrar/teacher/bursar, clinician/nurse/records/billing, pharmacist/storekeeper, lab technician/pathologist, SACCO teller/credit committee/finance, property manager, hotel front desk/housekeeping, restaurant cashier/kitchen and industry supervisor/technician.
3. Enforce tenant and branch isolation on every read, create, update, workflow action, export and file access.
4. Add audit trails for clinical record access and amendment, prescription validation/dispensing, laboratory result release, member KYC, SACCO transactions/loan approvals, rent/payment allocations, guest folio adjustments and platform administration.
5. Verify financial posting, idempotency, concurrency, approvals, reversals, data retention and privacy requirements using isolated seeded tenants and provider sandboxes before production use.
6. No production integration or operational certification is claimed by this frontend PR. Live API smoke tests require the deployed backend origin and dedicated test credentials.


## Finance and payroll API integration

The Finance and HR & Payroll modules use the authenticated `apiRequest` client, which attaches the bearer token and selected `X-Organization-ID` header and disables cached API responses. The client now accepts both relative API paths and backend routes that explicitly include `/api/v1`, preventing accidental double-prefix requests for the FX and statutory-remittance router.

Finance frontend workflows:
- Journal preparation through `POST /accounting/journals` creates a pending-approval draft; independent `POST /accounting/journals/{id}/approve` revalidates and posts it, while `POST /accounting/journals/{id}/reject` records a rejection reason. Posted-only reports exclude unapproved journals.
- Financial statements, trial balance, cash flow and bank statement import/matching/reconciliation through accounting endpoints.
- Budget creation uses the active open fiscal-period ID and repeatable budget lines (account, optional branch and amount); approval is a separate action and performance is loaded by budget ID.
- FX rate entry, foreign-currency posting, period-end revaluation and realized settlement use the explicitly versioned `/api/v1/accounting/fx/*` backend routes. The FX rate convention is foreign-currency units per one unit of the organization's base currency. For KES base and USD 1 = KES 130, enter approximately 0.0076923077 USD per KES; do not enter 130.

Payroll frontend workflows:
- Payroll rule sets require current official KRA, NSSF and SHA source evidence and independent approval before a payroll run can be calculated.
- Organization administrators, HR administrators, HR managers and payroll managers can prepare a complete calendar-month payroll run for selected employees or all eligible employees in the selected branch/currency. Preparation creates one immutable calculation snapshot and individual payslip records; submission and independent approval remain separate maker-checker steps.
- After approval, authorized HR/payroll users load payslips from `GET /payroll/runs/{id}/payslips` and download the server-generated combined PDF from `GET /payroll/runs/{id}/payslips.pdf` or print the API preview. The PDF is private/no-store and is generated from the approved snapshot, not mutable employee records.
- HR can queue separate employee-specific PDF attachments through `POST /payroll/runs/{id}/payslips/send`. Only employees whose account email matches the HR employee record and who have an active membership in the same organization are emailed; email notification preferences are respected. Missing links and opted-out accounts are reported as skipped.
- Delivery status is visible through `GET /payroll/runs/{id}/payslips/email-status`; failed items can be retried individually through `POST /payroll/runs/{id}/payslips/retry-email`. Repeat bulk-send clicks are idempotent. Provider acceptance is not an inbox delivery receipt.
- Payroll accounting mappings are loaded and saved through `GET/PUT /payroll/accounting-mapping`; approved payroll is posted to accounting using the dedicated workflow.
- Payment batches are submitted, independently approved and settled only with externally confirmed per-run payment references. Bank statement imports use structured transaction lines; exact matches are reconciled automatically and ambiguous exceptions require an audited manual resolution using the statement line ID.
- Statutory batches are created from approved payroll runs and use explicitly versioned `/api/v1/payroll/statutory-batches` routes. The return endpoint exports the calculation schedule; it does not file with KRA/NSSF/SHA or execute provider payments. Statutory remittance requires an exact imported bank statement line; a manually typed payment reference is not proof.

These screens invoke live API requests and display API errors rather than substituting sample data. The frontend changes do not establish that a deployed API is reachable or that a production tenant has been tested. Run the backend integration suite and isolated-tenant acceptance checks before enabling production payroll or finance operations. Do not use example IDs, dates, rates, or idempotency keys as live transaction data.


### General journal maker-checker workflow

- `POST /api/v1/accounting/journals` creates a balanced, tenant/branch-scoped journal in `pending_approval` state. It does not affect the ledger.
- `POST /api/v1/accounting/journals/{journal_id}/approve` requires a different finance user, rechecks the open accounting period, branch ownership, active accounts and balanced lines, then posts the journal atomically.
- `POST /api/v1/accounting/journals/{journal_id}/reject` records a reason and rejects a pending journal. Rejected and posted journals cannot be re-approved.
- Trial balance, cash flow, financial statements, bank reconciliation and budget actuals must read posted journals only. Draft/pending/rejected journals remain visible in the journal register but never affect reported balances.
- Posted journals remain immutable; corrections use a separately audited reversal journal.
