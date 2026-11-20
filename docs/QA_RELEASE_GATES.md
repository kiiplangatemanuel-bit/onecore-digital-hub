# OneCore QA and Release Gates

## Definition of done

A feature is complete only when requirements, database/schema, backend, frontend, authorization, validation, audit, tests, monitoring, documentation, deployment and user acceptance evidence are reviewed. Route presence or a successful build is not enough.

## Core test layers

1. Unit tests: calculation rules, validators, state transitions, idempotency and adapter behavior.
2. API contract tests: request/response schemas, status codes, error states and versioned paths.
3. Database tests: migrations, constraints, indexes, forced RLS, tenant/branch scoping and concurrent writes.
4. Frontend tests: loading, empty, validation, success, failure, unauthorized, mobile and keyboard behavior.
5. Integration tests: real frontend-to-API calls, workers, email, files, payment sandbox and webhooks.
6. End-to-end tests: representative user journeys with isolated synthetic tenants.
7. Security tests: cross-tenant reads/writes/exports, privilege escalation, IDOR, CSRF/XSS, secrets and callback replay.
8. Performance/recovery: concurrent workloads, queue backlog, backup restore, network interruption and rollback.

## Minimum cross-tenant negative tests

Create organizations A and B with separate owners, staff and branches. Attempt cross-tenant reads, updates, deletes, exports, attachment downloads, invitations, background jobs, AI retrieval, device commands, payroll payslips, payment callbacks and audit queries. Every unauthorized request must be denied without leaking record existence or sensitive fields.

## Payroll acceptance

- Employee lifecycle and branch/department assignment.
- Attendance and leave approval; duplicate/overlapping records.
- Effective-dated payroll rule evidence and independent rule approval.
- Full-period calculation, rounding, negative/zero pay, caps and statutory boundary cases.
- Submitter cannot approve own payroll; approver cannot bypass required workflow.
- Immutable snapshot and payslip totals reconcile to the run.
- Only authorized roles can load/print/export payslips; employee A cannot retrieve employee B's restricted payslip.
- PDF/print output has correct currency, pay period, employee identity, totals and page breaks.
- All-eligible payroll selection includes only employees in the active organization, selected branch and applicable currency; one run creates exactly one immutable payslip per included employee.
- Payslip email sending is blocked until independent payroll approval; each employee receives only their own individual PDF attachment.
- Bulk send is idempotent; repeat clicks do not duplicate queued messages. Missing account/email and email opt-out are surfaced as skips.
- HR can inspect queued, sending, failed and provider-accepted states; retry is limited to failed employee deliveries and uses a new idempotency key.
- Verify outbox encryption, HR-only tenant-scoped RLS read/insert policies, worker least privilege, attachment confidentiality, provider failures/retries and cross-tenant negative tests.
- Payment batch settlement requires provider/bank confirmation; duplicate references are rejected.
- Accounting posting, statutory schedule export, reversal and reconciliation are independently verified.

## POS and hardware acceptance

Run the matrix in [Hardware Integration](./HARDWARE_INTEGRATION.md). Include checkout, stock decrement, receipt, returns, shift close, M-Pesa callbacks, card-terminal sandbox, printer failures and duplicate/out-of-order commands. Physical device tests cannot be replaced by unit tests.

## Module inventory and coverage

Use `apps/api/app/modules/catalog.json` as the functional scope register and `docs/WORKSPACE_MODULES.md` plus `docs/FRONTEND_COMPLETENESS_MATRIX.md` as implementation references. For each module track: route, real API read, create/update/workflow actions, database migration, permissions, tenant/branch negative tests, audit, error states, automated test, UAT, docs and deployment evidence.

Do not assume the current 22 workspace routes equal the full 75-category product scope. Record a traceable mapping between catalog categories, modules and routes.

## Release decision

- **PASS:** all required checks passed and evidence is linked.
- **BLOCKED:** runner, provider, credentials, hardware, quota or environment prevented a trustworthy test.
- **FAIL:** a test executed and exposed a defect.
- **NOT RUN:** no execution evidence exists.

Production release requires no unresolved critical/high security defect, successful migration and restore checks, passing CI, authorized UAT, health/readiness checks, monitoring, rollback plan and sign-off. CI infrastructure failure is not a test pass. Provider credentials or live transactions must never be fabricated to obtain a green result.


## New completion-branch acceptance cases

- Payroll PDF: approved/paid-only export, correct attachment and \`%PDF-\` signature, content extraction, employee data access denial, cross-tenant denial, branch-scope denial, and physical print preview on Windows/macOS/Android supported browsers.
- POS bridge: queue a receipt atomically with a device-bound posted sale; verify local bridge poll, text-only receipt output, ESC/POS cut, acknowledgement, expired command rejection, device revocation and no human JWT requirement for device poll/ack.
- Card terminal: sandbox provider configuration, provider host allowlist, HMAC signature, idempotency, pending/approved/declined/timeout/cancel, amount/currency/terminal/reference mismatch, duplicate/out-of-order callbacks, and tenant/branch callback scoping. Never use live cardholder data in CI.
- AI execution: protected worker route, worker secret disabled/enabled behavior, approved job claim with SKIP LOCKED, actor/membership/entitlement/permission revalidation, read-after-write verification, failure state and Superadmin job monitoring.
