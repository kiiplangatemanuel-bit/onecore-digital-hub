# OneCore customer workspace module coverage

All workspace modules use the authenticated API client and the selected `X-Organization-ID`. Backend membership, role, branch and tenant checks remain authoritative. Empty/error responses are displayed as returned; the frontend does not substitute sample rows.

## Workspace routes

- `/app/billing`: subscription plans/current subscriptions/payment references, invoices, invoice approval/post/cancel/payment, aging.
- `/app/finance`: chart of accounts, journals, trial balance, statements, cash flow, FX rates/postings/revaluations, bank statements and fiscal periods.
- `/app/hr`: employees, leave, attendance, payroll rules/runs, payment batches and statutory remittance batches with submit/approve/record-payment actions.
- `/app/crm`: contacts, leads/stages, activities, quotes/issue/accept/conversion, orders, campaigns and forecast.
- `/app/inventory`: products, stock, movements, warehouses, transfers, reservations, batches, stocktakes, replenishment, valuation and alerts.
- `/app/pos`: catalog, current/open/close/review shift, operations, customers, devices, offline sync and conflicts.
- `/app/procurement`: suppliers, purchase orders/approval/cancellation/goods receipt, requisitions, supplier settlements, delegations and reconciliation.
- `/app/documents`: folders, private uploads, classification, downloads, shares, revoke, version history and version uploads.
- `/app/reports`: live audit, financial statements, invoice aging, cash flow, inventory valuation, POS operations, campaign ROI, forecast and supplier performance.
- `/app/developer`: organization API key issuance, usage and revocation.
- `/app/customer-admin`: members/roles/branch scopes, invitations, branches and custom domains.
- `/app/support`: organization support tickets.

The resource panel shows live API results and exposes request JSON editors for create and workflow actions. The backend validates each payload; placeholders such as record IDs, account IDs, branch IDs and payment references must be replaced with real values from the tenant.

## Platform administration

The manually accessed `/superadmin` route is not linked from public navigation and is marked noindex. The backend requires platform-admin authorization. It provides platform overview, organization status, user status, subscription plans, subscriptions, pending payment review, notices and audit records.

## Important operational requirements

1. Set `VITE_ONECORE_API_URL` to the actual production HTTPS API origin in the Lovable/hosting environment.
2. Set backend `CORS_ORIGINS` to the exact preview and production frontend origins.
3. Run Alembic migrations in the backend repository before deploying the new API.
4. Document upload requires server-side S3-compatible object storage and ClamAV scanning configuration. Uploads fail closed until both are ready.
5. Subscription payments are reference submissions requiring manual platform-admin verification. Automatic recurring charges and module-entitlement enforcement are not enabled yet.
6. Production deployment and real tenant/admin smoke tests remain pending until the API URL, storage/scanner settings and deployment workspace are confirmed.


## OneCore AI

The dedicated `/app/ai` interface is connected to the existing tenant-scoped AI gateway. It supports live provider status, saved conversation history, chat tasks (chat, summarize, explain, analyze, draft and code), multilingual prompts, usage totals, PDF/XLSX/CSV/TXT/Markdown upload analysis and conversation deletion. Provider credentials remain server-side. Capability flags such as voice, image generation, image understanding, autonomous tool execution and human-approved actions are shown as unavailable until the backend enables them. See [AI workspace integration](./AI_WORKSPACE.md).
