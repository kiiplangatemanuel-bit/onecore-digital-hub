# Customer workspace and restricted administration

## Customer workspace

The authenticated workspace is available at `/app`. Organization selection is stored in tab-scoped session storage and is sent as `X-Organization-ID` on tenant-scoped requests. The API remains responsible for membership, role, branch and tenant authorization.

The module routes are:

| Route | Live API read endpoint |
|---|---|
| `/app/crm` | `GET /api/v1/crm/contacts` |
| `/app/inventory` | `GET /api/v1/inventory/products` |
| `/app/billing` | `GET /api/v1/accounting/invoices` |
| `/app/finance` | `GET /api/v1/accounting/accounts` |
| `/app/hr` | `GET /api/v1/hr/employees` |
| `/app/procurement` | `GET /api/v1/procurement/orders` |
| `/app/pos` | `GET /api/v1/pos/shifts/current` |
| `/app/reports` | `GET /api/v1/operations/audit` |
| `/app/support` | `GET /api/v1/support/tickets` |
| `/app/ai` | `GET /api/v1/ai/status`, `/sessions`, `/usage`; `POST /chat`, `/analyze-file`; `DELETE /sessions/{id}` |
| `/app/billing-credit-notes` | `GET /api/v1/accounting/credit-notes`; `POST /api/v1/accounting/credit-notes/{id}/refund` |
| `/app/billing-refunds` | `GET /api/v1/accounting/refunds` |
| `/app/finance-journals` | `GET /api/v1/accounting/journals` |
| `/app/finance-trial-balance` | `GET /api/v1/accounting/trial-balance` |
| `/app/finance-bank-statements` | `GET /api/v1/accounting/bank-statements` |
| `/app/finance-operations` | `GET /api/v1/accounting/accounts`, `/journals`, `/bank-statements`, `/bank-statements/{id}`, `/bank-statements/{id}/candidates`, `/fiscal-periods`, `/financial-statements`, `/fx/rates`; `POST /journals`, `/bank-statements`, `/bank-statements/{id}/match`, `/bank-statements/{id}/reconcile`, `/budgets`, `/fx/rates`, `/fx/revaluations`, `/fx/settlements`; `GET /budgets/{id}/performance` |
| `/app/hr-attendance` | `GET /api/v1/hr/attendance`; `POST /api/v1/hr/attendance/{id}/decision` |
| `/app/payroll-payment-batches` | `GET /api/v1/payroll/payment-batches` |
| `/app/payroll-statutory` | `GET /api/v1/payroll/statutory-batches` |
| `/app/payroll-operations` | `GET /api/v1/hr/employees`, `/payroll/runs`, `/payroll/runs/{id}/payslips`, `/payroll/payment-batches`, `/payroll/statutory-batches`, `/payroll/bank-statements`; `POST /payroll/runs`, run submit/approve and `/post-to-accounting`, `GET/PUT /payroll/accounting-mapping`, payment-batch create/submit/approve/settle, statutory-batch create/submit/approve/record-payment/return, bank-statement import/list/resolve |
| `/app/inventory-stock` | `GET /api/v1/inventory/stock` |
| `/app/inventory-reservations` | `GET /api/v1/inventory/reservations` |
| `/app/inventory-stocktakes` | `GET /api/v1/inventory/stocktakes`; `POST /api/v1/inventory/stocktakes/{id}/approve` |
| `/app/inventory-valuation` | `GET /api/v1/inventory/valuation` |
| `/app/procurement-requisitions` | `GET /api/v1/procurement/requisitions`; submit/approve workflow POST routes |
| `/app/procurement-reconciliation` | `GET /api/v1/procurement/accounting-reconciliation` |
| `/app/pos-report` | `GET /api/v1/pos/operations/report` |
| `/app/school-classes` | `GET /api/v1/school/classes` |
| `/app/school-learners` | `GET /api/v1/school/learners`; `POST /api/v1/school/learners/{id}/admit` |
| `/app/school-assessments` | `GET /api/v1/school/assessments`; `POST /api/v1/school/assessments/{id}/publish` |
| `/app/pharmacy-batches` | `GET /api/v1/pharmacy/batches` |
| `/app/pharmacy-prescriptions` | `GET /api/v1/pharmacy/prescriptions` |
| `/app/lab-orders` | `GET /api/v1/lab/orders`; `POST /api/v1/lab/orders/{id}/start-processing` |
| `/app/lab-critical-alerts` | `GET /api/v1/lab/critical-alerts` |
| `/app/sacco-loan-products` | `GET /api/v1/sacco/loan-products` |
| `/app/sacco-loan-applications` | `GET /api/v1/sacco/loan-applications` |
| `/app/developer-api-keys` | `GET /api/v1/developer/api-keys?organization_id={activeOrganizationId}`; `POST /api/v1/developer/api-keys`; `POST /api/v1/developer/api-keys/{id}/revoke` |
| `/app/subscription-plans` | `GET /api/v1/subscription-plans` |\n| `/app/subscriptions` | `GET /api/v1/subscriptions/current`, `/subscriptions/payments`; `POST /api/v1/subscriptions`, `/subscriptions/{id}/payments`, `/subscriptions/{id}/cancel` |
| `/app/files` | `GET /api/v1/files`, `/files/{id}/versions`, `/files/shares`; `POST /files/folders`, `/files/upload`, `/files/{id}/versions`, `/files/{id}/shares`; `GET /files/{id}/download`; `DELETE /files/{id}`; `POST /files/shares/{id}/revoke` |
| `/app/customer-members` | `GET /api/v1/members`; `PATCH /api/v1/members/{membership_id}` |
| `/app/hr-operations` | `GET /api/v1/hr/employees`, `/hr/leave-requests`, `/hr/attendance`; `POST /hr/employees`, `/hr/employees/{id}/employment-status`, `/hr/employees/{id}/leave`, `/hr/attendance`, `/hr/leave-requests/{id}/decision`, `/hr/attendance/{id}/decision` |\n| `/app/pos-sales` | `GET /api/v1/pos/sales` |
| `/app/procurement-supplier-statements` | `GET /api/v1/procurement/supplier-statements` |\n| `/app/customer-invitations` | `GET`, `POST /api/v1/invitations`; `DELETE /api/v1/invitations/{id}` |
| `/app/crm-leads` | `GET /api/v1/crm/leads` |
| `/app/crm-activities` | `GET /api/v1/crm/activities` |
| `/app/crm-campaigns` | `GET /api/v1/crm/templates` |
| `/app/finance-fx` | `GET /api/v1/accounting/fx/rates` |
| `/app/hr-leave` | `GET /api/v1/hr/leave-requests` |
| `/app/payroll-runs` | `GET /api/v1/payroll/runs` |
| `/app/inventory-warehouses` | `GET /api/v1/inventory/warehouses` |
| `/app/inventory-transfers` | `GET /api/v1/inventory/transfers` |
| `/app/procurement-suppliers` | `GET /api/v1/procurement/suppliers` |
| `/app/procurement-receipts` | `GET /api/v1/procurement/goods-receipts` |
| `/app/procurement-settlements` | `GET /api/v1/procurement/supplier-settlements` |
| `/app/school` | `GET /api/v1/school/dashboard` |
| `/app/healthcare` | `GET /api/v1/healthcare/wards` |
| `/app/pharmacy` | `GET /api/v1/pharmacy/medicines` |
| `/app/laboratory` | `GET /api/v1/lab/tests` |
| `/app/sacco` | `GET /api/v1/sacco/members` |

Create forms are connected to CRM contacts, inventory products, subscription plan/subscription records, organization invitations and developer API-key issuance. Workflow actions use the backend's exact routes for invoice approval/posting/payments/refunds, HR leave and attendance decisions, payroll run submission/approval, inventory transfer dispatch/receive, stocktake approval, procurement requisition submission/approval, learner admission, assessment publication, laboratory processing and lifecycle transitions. The SACCO and loan APIs return paginated `items` envelopes, which the UI unwraps. No module is populated with fabricated example records. Remaining operations without a dedicated form are explicitly listed in the completeness matrix.

## Superadmin

The restricted route is `/superadmin`. It is intentionally absent from public navigation and search and is marked noindex. Security is enforced by the backend, not by URL secrecy.

The expanded page consumes the protected `/api/v1/admin/platform/*` APIs for overview, organization/user listing and status changes, subscription plans, subscription payment verification, subscriptions and platform audit. Notice creation/publication remains on `/api/v1/admin/notices`. Every action requires platform-admin authorization and backend audit logging. Full CMS, maintenance, release management and emergency rollback remain separate scope.

## Verification and deployment

The frontend CI workflow installs from the committed Bun lockfile, runs ESLint, builds (which regenerates TanStack's file-route tree), and then runs Vitest. The new route test checks the customer module routes and verifies that Superadmin is not exposed in public navigation.

Production deployment remains blocked until:
1. CI passes.
2. `VITE_ONECORE_API_URL` is set to the real HTTPS API origin in the hosting environment.
3. Backend CORS allows the exact production frontend origin.
4. The production API is tested with an authorized customer tenant and a separate platform administrator account.
5. Lovable/hosting deployment and post-deploy health checks are verified.


## OneCore AI

The dedicated `/app/ai` interface is connected to the existing tenant-scoped AI gateway. It supports live provider status, saved conversation history, chat tasks (chat, summarize, explain, analyze, draft and code), multilingual prompts, usage totals, PDF/XLSX/CSV/TXT/Markdown upload analysis and conversation deletion. Provider credentials remain server-side. Capability flags such as voice, image generation, image understanding, autonomous tool execution and human-approved actions are shown as unavailable until the backend enables them. See [AI workspace integration](./AI_WORKSPACE.md).


## Guided finance and payroll workflows

- Finance bank-statement import accepts structured line rows; the workspace fetches statement detail and candidate posted bank-ledger lines. Matching posts to `POST /api/v1/accounting/bank-statements/{id}/match`, where the backend verifies tenant, branch, bank account, statement period, amount equality and uniqueness. Reconciliation posts to the existing `/reconcile` endpoint and fails while any line remains unmatched.
- Budget creation submits multiple revenue/expense lines in one `POST /api/v1/accounting/budgets` request; backend validates every account and branch.
- FX revaluation and settlement forms map directly to the typed `FxRevaluationIn` and `FxSettlementIn` contracts. The backend owns calculations, idempotency, account-type validation and journal posting.
- Payslips can be printed or saved as PDF through the browser print dialog. The source values are the immutable payslip API snapshots; the browser print output is not a digitally signed employer document.
- Payroll settlement and statutory payment forms collect references and amounts after funds have been transferred externally. The backend validates approvals and exact totals before creating settlement journals. The forms do not initiate bank/M-Pesa transfers.
- Statutory return schedules can be downloaded as JSON calculations. They are not KRA, NSSF or SHA filing submissions or receipts.
- Provider execution and electronic filing remain disabled until each authority/provider has approved onboarding, documented API/payload/callback specifications, credentials stored in server-side secrets, verified callback endpoints, reconciliation procedures and production UAT. The existing Daraja POS collection/refund routes are not silently reused for payroll payouts.
