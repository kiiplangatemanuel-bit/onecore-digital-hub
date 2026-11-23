# Priority 3 — Shared services completion and acceptance

**Repository:** kiiplangatemanuel-bit/onecore-digital-hub  
**Work branch:** priority-3-shared-services  
**Status:** source review and acceptance-contract alignment in progress; no runtime or CI acceptance is claimed.

## Architecture boundary

Keep OneCore as one modular monolith: canonical frontend source in src/, mirrored deployment frontend in apps/web/, one FastAPI API in apps/api/, and the existing PostgreSQL production authority. Shared services are called through API/service contracts by all nine integrated solution categories. Do not create per-category copies of identity, permissions, workflow, documents, notifications, audit, integrations, reconciliation or reporting.

All destructive, concurrency, migration, RLS and provider tests run only against disposable PostgreSQL and provider sandboxes. Never point acceptance tests at production. Do not weaken required CI checks to work around the hosted-runner allocation blocker.

## Source-backed implementation baseline

| Shared service | Existing foundation found in source | Acceptance still required |
|---|---|---|
| Permissions and entitlements | Central authorization helpers, role grants, membership overrides, entitlement checks and server-side route dependencies | Route-by-route permission matrix; object-level and negative tests for every role; Superadmin vs organisation-admin separation; prove entitlement and permission are independent gates |
| Branch management | Verified branch context, branch-scoped queries, restrictive RLS migration and branch-aware workflow/notification fan-out | Cross-branch list/detail/write/export/search/file/workflow/report tests; parent-child ownership checks; two-ended transfer authorization and atomicity |
| Workflow and approvals | Workflow definitions/instances, maker-checker, sequential steps, parallel any/all/quorum, eligible approver resolution, escalation, definition version snapshots and explicit pending-instance migration | HTTP/API lifecycle tests, concurrent decisions and duplicate rejection on PostgreSQL, impossible quorum, early rejection, maker/last-editor separation, branch/tenant denial, version migration and notification atomicity |
| Documents | Managed-file, share and version routes; private-object metadata, hash/version and fail-closed malware scanning; audited restore endpoint now copies a clean historical version to a new private object key and creates a new version | Execute scanner tests and object-store copy/rollback tests; expiring/revoked share URLs; tenant/branch access denial; retention evidence |
| Notifications | Email outbox; encrypted SMS/WhatsApp outbox; opt-in preferences; bounded retry worker; provider receipt callbacks; explicit `dead_letter` state, timestamp, tenant/branch-scoped listing and audited one-shot retry endpoints | Execute retry exhaustion/dead-letter tests; worker provision/health and restart recovery; duplicate/stale/forged receipt denial; provider sandbox evidence; email acceptance vs mailbox delivery distinction |
| Audit | Audit events, immutable database controls and transactional audit writes in key workflows | Inventory every sensitive route; prove actor/org/branch/correlation/evidence fields; denied-action audit without data leakage; PostgreSQL immutability and append-only privilege tests |
| Integrations | Provider catalogue, organisation assignments/configuration APIs, opaque secret references and governance/audit foundations | Complete API and UI role tests; provider-specific adapters and health probes; credential rotation; signed webhook verification; callback replay; certification and production activation gates |
| Reconciliation | Domain-specific payment, M-Pesa settlement, bank statement, supplier statement, payroll and accounting reconciliation paths | Common reconciliation contract, exception lifecycle, one-to-one matching, amount/currency/account validation, idempotent replay, balanced ledger proof and cross-domain control totals |
| Reporting | Accounting statements/cash-flow, customer/supplier statements and operational domain reports | Common tenant/branch/date/currency contract; row-level permission checks; export audit; timezone boundaries; source-to-ledger tie-outs; scheduled report delivery and BI acceptance |

The workflow engine source already contains parallel/quorum decision logic and workflow-version migration. The shared workflow status document previously described these as unimplemented; it has been corrected on this work branch. Code presence is not proof that persisted endpoint behavior, concurrency or production delivery has passed.

## Shared contracts to standardize

### Authorization context

Every protected request resolves, server-side: authenticated actor and active session/MFA state; organisation membership and platform role where applicable; active organisation and selected branch; role grants plus organisation-specific permission grants and member overrides; product/package subscription entitlement; object relationship and domain-specific policy; and maker/checker and approval policy for sensitive transitions.

A client-supplied organisation or branch identifier is a selector to validate, never authority. Denied cross-tenant or cross-branch access must not reveal whether a foreign resource exists.

### Workflow contract

A workflow definition has a stable identifier, immutable version history, module key, branch policy, maker/checker policy, ordered steps, assignee policy, approval mode, quorum threshold, SLA and escalation policy.

A workflow instance binds the exact resource identifier and resource version/snapshot. Each decision records actor, decision, reason, time, step key, definition version and approval count. Duplicate decisions are rejected. A quorum is approved only at its threshold and rejected as soon as that threshold becomes impossible. Rejected, expired, cancelled or superseded decisions cannot be reused. A pending instance may migrate only through an explicit, audited mapping from its active step key to the current definition version.

### Notification contract

Persist the notification/outbox record in the same transaction as the business state transition. Delivery workers claim rows safely across instances, use idempotency keys, bounded retry/backoff and expiry, and record provider message IDs and final receipts. Treat queued/accepted/sent/delivered/read/failed/expired as distinct states where the provider supports them. Callback authentication, callback-token expiry, signature verification and replay protection are mandatory. Preferences and consent are per recipient and channel.

### Document contract

Keep object bytes private and metadata tenant/branch scoped. Each version records content hash, size, media type, creator and timestamp. Uploads remain quarantined until required content/malware checks pass. Shares are least-privilege, expiring and revocable. Download authorization is re-evaluated server-side at access time; a previously issued URL must not become a permanent authorization grant. Restore creates a new auditable version or pointer transition; it does not erase history.

### Integration and webhook contract

Catalogue availability, organisation assignment, configuration presence, sandbox verification, certification and production activation are separate states. Store only opaque secret-manager references in the database. Adapters normalize provider request/response identifiers, signature checks, timeouts, retries, final provider status and settlement references. Every inbound webhook has provider identity, verified signature result, stable provider event ID/idempotency key, tenant resolution evidence, processing state and reconciliation outcome. Never infer provider success from a client-supplied reference or HTTP acceptance alone.

### Reconciliation and reporting contract

A reconciliation item should have a stable source identity and include organisation, optional branch, source system/provider, external reference, amount, currency, effective timestamp, source evidence reference, idempotency key and normalized status. Matching must be one-to-one unless an explicitly approved allocation model supports splits. Enforce amount/currency/account/merchant/reference checks; preserve unmatched and ambiguous exceptions for review; never auto-clear duplicate or amount-mismatch exceptions. A successful match links both source and target records and produces an auditable result. Ledger posting remains a separate authorized action.

Reports must declare organisation/branch scope, date range and timezone, currency basis, source tables/read model, inclusion/exclusion rules, permission requirement and export audit behavior. Financial reports must tie to their control accounts and subledgers. Report generation and exports must preserve tenant/branch context in asynchronous jobs.

## Required acceptance suites

1. Authorization: role × action × module matrix; organisation admin, branch admin, manager, finance roles, approver and viewer; allowed and denied route tests; object-ID substitution; inactive membership; cross-tenant and cross-branch attempts.
2. Workflow: sequential and parallel any/all/quorum; all rejection paths; impossible quorum; concurrent approvals; duplicate/replayed decisions; maker/checker; SLA escalation dedupe; definition update and pending-instance migration; notification transaction rollback.
3. Documents: upload, scan clean/infected/timeout, immutable version, share grant/revoke/expiry, download authorization, cross-tenant and branch denial, restore and audit.
4. Notifications: preference/consent, email/SMS/WhatsApp provider contracts, encrypted payload, retry/backoff, worker restart, rate-limit/5xx, receipt signature, duplicate/forged/stale callback, expiry and dead-letter visibility.
5. Audit: append-only database enforcement, transactional coupling, privileged/denied action coverage, before/after snapshots or immutable references, tenant/branch and request correlation.
6. Integrations: catalogue governance, assignment, safe configuration, secret redaction, sandbox verification, callback signature/replay, provider status transitions, credential rotation and organisation isolation.
7. Reconciliation/reporting: exact/partial/split/unmatched/duplicate/mismatch/reversed cases; concurrent same-key requests; source-to-ledger totals; timezone boundary; branch/tenant export denial; export audit and reproducible report snapshot.

## Exit evidence

Priority 3 is complete only when all shared-service suites run successfully on disposable PostgreSQL and CI has actual job steps/logs; the added suites are not acceptance evidence until executed; cross-tenant and cross-branch negative tests pass at API and RLS layers; concurrent workflow decisions and reconciliation/idempotency tests pass; document scanning, notification delivery receipts and provider webhooks pass sandbox/contract tests; reporting control totals reconcile to accounting/subledgers; and the exact commit, migration head, test reports, environment identifiers and reviewer/UAT sign-offs are recorded.

No production migration, provider activation, worker plan change, service creation or production deployment is authorized by this document. Production promotion remains a separate reviewed release decision.

## Priority 3 implementation increment — 23 November 2026

The following repository changes are now present on the draft branch:

- Route permission mapping tests cover every canonical tenant module for GET/POST/PATCH/DELETE and explicitly distinguish workflow manage/update actions.
- Branch-isolation tests cover selected-branch intersection, forged selected branches, denial of out-of-scope and unscoped records for branch-limited memberships, and organization-wide records for all-branch memberships.
- Integration registry tests inspect every registry route's authorization dependencies, verify workspace membership/current-user guards, and ensure sandbox configuration is never represented as provider connectivity verification.
- Developer webhook lifecycle tests verify the exact raw-body HMAC emitted by the delivery worker and idempotent enqueueing for duplicate endpoint/event IDs.
- Notification worker tests cover recovery of stale `sending` rows after worker interruption, retry exhaustion into dead-letter, receipt expiry and manual retry authorization.
- Document restore now locks the latest version row while allocating the next immutable version number, reducing concurrent restore version-number races.

These are additional test cases and implementation safeguards, not evidence that the tests have passed. GitHub Actions jobs continue to fail before exposing any job steps or logs.

## Shared contract design requirements

Before a reconciliation or reporting endpoint is marked accepted, its request/response contract must include:

- `contract_version` and a stable `report_type` / `reconciliation_type`;
- authenticated `organization_id` and effective branch scope derived server-side (never trusted from a client-supplied tenant ID);
- explicit currency code and precision, with FX source/rate/timestamp when conversion is performed; mixed-currency totals must never be silently summed;
- immutable source identifiers, source-to-ledger references, period bounds and source completeness/truncation indicators;
- idempotency keys for state-changing reconciliation runs, with a unique tenant + operation + key constraint and request-hash conflict detection;
- audit events for creation, approval, execution, export, retry and reversal, including actor, tenant, branch, currency, source references and outcome;
- stable machine-readable statuses and blocker codes, plus paginated results and export limits.

Current `GET /api/v1/accounting/industry-reconciliation` is a read-only common accounting control, not the complete cross-industry reconciliation API. It deliberately returns blockers for all nine source families until immutable source-to-ledger adapters and their acceptance tests exist. Do not interpret `ready=false` as a clean close.

The integration registry likewise remains a configuration/catalogue boundary. It does not yet perform provider-specific live sandbox verification. A configured integration must remain `connection_verified=false` until an adapter executes an authenticated provider test and records a verifiable receipt.

