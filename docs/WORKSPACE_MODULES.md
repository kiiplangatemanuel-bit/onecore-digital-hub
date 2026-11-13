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

The existing create forms are wired to the CRM contact and inventory product POST endpoints. The additional CRM, finance, HR/payroll, inventory, procurement and industry workspaces in this phase are live read views only. Write actions remain unavailable until exact request schemas, role requirements, approval rules and tests are integrated. The SACCO list response is unwrapped from its API pagination envelope; no sample records are inserted. The UI never fills a module with fabricated example records.

## Superadmin

The restricted route is `/superadmin`. It is intentionally absent from public navigation and search and is marked noindex. This is only obscurity for the public UI: security is enforced by the backend.

The current server-side controls used by the page are:

- `GET /api/v1/admin/overview` — requires `root_superadmin` or `platform_admin`.
- `POST /api/v1/admin/notices` and `POST /api/v1/admin/notices/{id}/publish` — protected platform notice workflow.

The central Superadmin CMS/administration module in the backend currently documents itself as scaffold-only. Therefore this frontend does not claim to provide platform-wide user suspension, tenant lifecycle management, CMS publishing, security policy controls, audit exports, maintenance controls or complete governance workflows. Those capabilities require corresponding backend services, persistence, authorization and audit endpoints before they can safely be exposed.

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
