# OneCore Corporate Management Suite

This is OneCore's internal corporate operations workspace. It is separate from tenant CRM: tenant CRM continues to manage each customer's own contacts and sales activity, while these records represent OneCore's own global pipeline and delivery work.

## Access and data protection

- Frontend: `/admin/corporate`; enter through the existing `/admin/login` flow.
- API: `/api/v1/corporate/*`.
- Every API operation requires the existing platform administrator dependency. That dependency requires verified MFA for privileged roles.
- The new corporate tables are global internal records, not customer-tenant records. PostgreSQL enables and forces RLS; the policy allows the existing `onecore_api` role to act only when the signed-in user is a `root_superadmin` or `platform_admin`.
- All create, stage, assignment and lifecycle changes write to the existing audit event stream.
- Staff entries reference existing OneCore user accounts. This feature does not create accounts, issue passwords or independently grant platform roles.

## Included workflows

- Global sales leads with pipeline stages, value/currency, owner and next follow-up.
- Least-open-leads assignment to active Corporate Staff in the sales team when a lead is created without an owner.
- Conversion of existing support enquiries into sales leads, including an immediate follow-up task.
- Conversion of won leads into customer accounts.
- Customer account directory and contract register with status and renewal dates.
- Service delivery projects, project managers, staff assignments and project status.
- Staff directory records linked to existing OneCore users.
- Follow-up queue with completion tracking.
- Customer/project/contract document metadata linked to private object-storage keys.
- Existing support-ticket inbox surfaced in the corporate workspace.
- Pipeline, won-opportunity, contract-booking, project-budget and overdue-follow-up summaries.

## API outline

- `GET /dashboard`, `GET /reports`
- `GET|POST /leads`, `PATCH /leads/{id}`, `POST /leads/{id}/convert-to-customer`
- `GET|POST /customers`
- `GET|POST /contracts`, `PATCH /contracts/{id}/status`
- `GET|POST /projects`, `PATCH /projects/{id}/status`, `GET|POST /projects/{id}/assignments`
- `GET|POST /staff`, `PATCH /staff/{id}/status`
- `GET|POST /followups`, `POST /followups/{id}/complete`
- `GET|POST /documents`
- `GET /support-tickets`, `POST /support-tickets/{id}/convert-to-lead`

## Deliberate integration boundaries

- Contract values and won opportunity values are booked pipeline/contract measures, not recognized or collected revenue. Actual revenue must be reconciled from OneCore's accounting invoices and payment ledger before it is reported as revenue.
- Document records hold private storage references. The UI does not expose public URLs or upload raw file bytes. Upload/download must use the existing private Document Centre storage workflow and its access controls.
- Follow-up tasks are created automatically on enquiry conversion and when a lead is created with a follow-up date. This increment does not yet send email/SMS reminders or run a background reminder worker.
- Support tracking reads the existing SupportTicket records; it does not create a second helpdesk.
- The suite is not deployed to production by this branch. Run migration 0071 and the backend/frontend test suites in staging, verify the configured `onecore_api` RLS role, then promote through the normal release process.
