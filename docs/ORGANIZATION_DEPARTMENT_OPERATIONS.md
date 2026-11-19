# Organization, department and employee operations

All backend examples below use the versioned `/api/v1` API prefix.

This increment adds a real department-task lifecycle to the unified OneCore workspace.
It reuses the existing organization memberships, branch scope, PostgreSQL RLS,
workflow notification inbox and audit events. It does not create a second identity
system or a parallel database.

## Organization administrator setup

The existing organization APIs provide the setup sequence:

1. Register the organization and its initial owner.
2. Create branches with `POST /api/v1/branches`.
3. Invite employees with `POST /api/v1/invitations`; invitation tokens are single-use,
   hashed in storage and expire.
4. Assign organization roles and branch scopes with
   `PATCH /api/v1/members/{membership_id}`.
5. Configure the role permission matrix at
   `GET/PUT /api/v1/workspace/permissions/roles`, inspect all individual overrides at
   `GET /api/v1/workspace/permissions/overrides`, and manage a member's overrides at
   `/api/v1/workspace/permissions/memberships/{membership_id}/overrides`.
6. Inspect effective workspace access at `GET /api/v1/workspace/access`.
7. Configure enabled modules at `GET/PUT /api/v1/workspace/modules`.

Module activation is a tenant-level administrator choice bounded by the active
subscription plan. The API rejects modules outside the plan, records the change
in the tenant audit log and enforces the enabled-module list in the shared
`active_membership` dependency used by protected business API routes. Existing
organizations with no activation record retain their current plan entitlements
until an administrator saves a selection. Disabling a module preserves its data;
it blocks further API access until re-enabled. Plan changes and new entitlements
still require the authorized subscription/platform administration process.

## Department manager and employee operations

The new department operations API is under the existing workflow entitlement:

- `GET/POST /api/v1/workflows/departments`
- `PATCH /api/v1/workflows/departments/{department_id}`
- `GET /api/v1/workflows/departments/{department_id}/members`
- `GET/POST /api/v1/workflows/department-tasks`
- `POST /api/v1/workflows/department-tasks/{task_id}/submission`
- `PATCH /api/v1/workflows/department-tasks/{task_id}/review`
- `GET /api/v1/workflows/department-performance` (department and per-employee report)
- `GET /api/v1/workflows/my-dashboard` (employee's assigned work, completion, overdue items and unread notifications)

Departments require at least one active manager. Department manager assignments
must belong to the organization and have an authorized manager/HR role. Branch
departments can only be managed by managers authorized for that branch.

Task assignment verifies the employee is an active organization member and, for
branch tasks, that the employee's membership includes the task branch. Employees
can submit only their own assigned tasks. Managers can review only tasks in
departments they manage; organization HR administrators and HR managers have
the oversight permissions described in the API. A task creator or assignee cannot
review their own task. Rejected work can be resubmitted and the complete submission
and review history is retained in the record.

Assignments and submissions generate organization/branch-scoped entries in the
existing workflow notification inbox. Mutations append audit events. Department
performance reports count assigned, submitted, approved and overdue tasks.

The unified `/app/workflows` workspace now includes the employee personal dashboard,
department setup, employee assignment, employee submission, manager review,
notifications and per-employee department performance reporting.

## Developer workspace

The developer workspace now exposes:

- API key lifecycle: `/api/v1/developer/api-keys`
- Per-key usage history: `/api/v1/developer/api-keys/{key_id}/usage`
- Application monitoring: `GET /api/v1/developer/overview` (active keys, 24-hour
  request/error counts and webhook delivery counts)
- Integration/API documentation metadata: `GET /api/v1/developer/documentation`
- Interactive OpenAPI documentation: `/docs` and `/openapi.json`
- Signed webhook lifecycle, delivery history and retry:
  `/api/v1/developer/webhooks`

API key secrets are returned only once and stored as hashes. Webhook signing
secrets are encrypted at rest; destinations must use HTTPS and delivery retries
are bounded. Developer API key scopes are enforced per endpoint. The
implemented read-only scopes are `organization:read` and
`procurement:suppliers:read`; the latter exposes only the tenant's minimal
supplier directory fields and requires the key owner to retain active
procurement entitlement and read permission. Sandbox keys return synthetic
supplier fixtures only. A developer key cannot call payment, accounting,
webhook-management or other module APIs unless a matching scope and protected
endpoint are explicitly implemented. Developer production credentials must be
managed as secrets and never copied into frontend code.

## Real-money and production safeguards

Department tasks are operational work items; they do not themselves move money.
Payroll, invoices, payment batches, M-Pesa and general-ledger operations must use
their dedicated finance APIs and their approval, idempotency, accounting-posting
and reconciliation controls. Never mark an external payment as settled without
a verified provider response or bank reconciliation.

This code increment is not a production certification. Before live use, run the
backend and frontend CI suites, migration/RLS tests on staging PostgreSQL, tenant
and branch negative tests, backup restoration, provider sandbox reconciliation,
monitoring/alert checks and customer UAT. Production credentials and payment
provider onboarding remain environment- and customer-specific release gates.
