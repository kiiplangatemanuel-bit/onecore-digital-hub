# OneCore AI module query tools

## Current API contract

Authenticated OneCore AI chat requests are routed to a read-only module adapter when the prompt clearly identifies one supported module: finance, HR/payroll, inventory, school, SACCO, or procurement. Ambiguous cross-module prompts are rejected for clarification. The explicit endpoint is:

- `POST /api/v1/ai-platform/module-tools/query`
- Body: `{"question":"Which stock items are low?","module":"inventory","branch_id":null,"limit":25}`

The shared OneCore AI chat endpoint also uses the same adapter for recognized business questions. Both paths require the existing active organization context, AI feature access, module entitlement and the caller's effective module `read` permission. The organization ID comes only from the verified membership context, never from the prompt or request body.

## Data safety

The adapter is read-only. It uses only registered SQLAlchemy tables with an `organization_id` column and a static module-specific table-prefix allow-list. It adds organization predicates in SQL, narrows branch-scoped requests to tables with a branch key, limits result counts, and omits identifiers, credentials, contact fields, employee/member/student/patient fields and other sensitive columns. No arbitrary SQL, model-generated SQL, mutations, payment operations or payroll execution are exposed.

The database runtime role and existing PostgreSQL RLS remain additional enforcement layers. This adapter does not weaken or disable RLS. If a table is not registered, lacks an organization key, or is outside the module allow-list, it is not queried.

## Approval and execution

The existing AI agent proposal flow persists execution proposals as tenant-owned records and requires a separate organisation-admin approval by a different user before the supported allow-listed action worker can execute. Existing supported execution operations remain CRM activity, support ticket actions and starting an existing approval workflow. Finance, payroll, inventory, school, SACCO and procurement mutations are deliberately not added to the execution allow-list in this read-only increment. They must remain read-only until dedicated domain-specific action handlers, maker-checker workflow bindings, idempotency, reconciliation, and failure-recovery tests are reviewed.

## Release gates

Before production enablement, run the backend test suite and PostgreSQL integration tests against an isolated staging database. Confirm each registered table's tenant RLS policy, branch semantics, column redaction and table-prefix mapping. Verify organization A cannot retrieve organization B data using the real API and the production-equivalent database role. Validate role revocation and module entitlement revocation take effect immediately. Verify approved execution jobs, audit events, retry/dead-letter behavior and worker/API authentication separately.

No production database migration or production deployment is required for this read-only adapter increment. Do not enable sensitive execution through environment flags as a substitute for domain-specific approval and authorization tests.
