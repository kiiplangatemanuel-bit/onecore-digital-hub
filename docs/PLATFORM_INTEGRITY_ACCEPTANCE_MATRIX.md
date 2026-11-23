# OneCore Platform Integrity Acceptance Matrix

## Status and safety boundary

This document defines the release gate for cross-organisation isolation, branch isolation, authorization, maker-checker, inventory, finance, idempotency, audit, healthcare, hospitality/property and provider integrations.

All destructive, concurrency, migration and recovery tests MUST use disposable PostgreSQL or an isolated staging database. Never point test suites at production. Provider tests MUST use provider sandboxes and synthetic test accounts. Production promotion requires signed UAT, verified backups and restoration evidence, migration review, monitoring and an approved release window.

A feature is not accepted because its route exists or a frontend form submits. Acceptance requires browser -> API -> database -> ledger/provider evidence.

## 1. Tenant isolation

Seed at least two independent organisations, each with multiple branches and distinct users, records, invoices, stock, patients/guests/tenants and payment references.

For every tenant-owned route and resource, test:
- list/read by own organisation succeeds;
- read/update/delete by another organisation fails without disclosing whether the foreign record exists;
- foreign IDs in nested resources, bulk requests, exports, file links and workflow actions are rejected;
- client-supplied X-Organization-ID cannot override authenticated membership or verified host context;
- queued jobs, scheduled tasks, webhook processing and report exports preserve the original organisation scope;
- database RLS rejects cross-tenant access even when application filters are accidentally omitted.

Pass: zero cross-tenant reads or writes, including nested resources, asynchronous work and direct API calls.

## 2. Branch isolation

Seed branches A and B in each organisation, plus organisation-wide records. Test users scoped to A, B, both, and all branches.

Exercise every read, create, update, delete, approval, export, stock movement, reservation, invoice, payment, refund, settlement and report endpoint for:
- omitted branch context;
- selected branch context;
- explicit foreign branch IDs;
- records linked to another branch through a parent/child relationship;
- transfers between branches with both source and destination authorization;
- organisation-wide records, which may be visible according to policy but must not become a path to other branch data.

Pass: the API query itself is branch-scoped; hiding UI rows is not sufficient. For transfers, both ends must be authorized and the movement must be atomic.

## 3. Role-by-role permission matrix

The central role grants are least-privilege defaults. Organization-specific permission grants and member overrides remain separately evaluated by `has_effective_permission`. Route-specific clinical, privacy, finance and approval rules remain mandatory in addition to coarse module actions.

| Role code | Module grants | Coarse actions | Explicit exclusions |
|---|---|---|---|
| org_admin | All tenant modules and customer-admin | read/create/update/delete/manage | Still subject to maker-checker, privacy, audit and branch context |
| branch_admin | All tenant modules except customer-admin | read/create/update/delete | No tenant-wide role/branch governance |
| hospital_clinician | hospital | read/create/update | No delete/manage, finance or pharmacy posting |
| hospital_nurse | hospital | read/create/update | No delete/manage or finance |
| hospital_receptionist | hospital, billing | read/create | No clinical update, finance or approval |
| pharmacist | pharmacy, hospital | read/create/update | No finance, delete or manage |
| laboratory_technician | laboratory, hospital | read/create/update | No finance, delete or manage |
| hotel_receptionist | hotel, billing | read/create/update | No finance, delete or manage |
| hotel_manager | hotel, inventory, billing, reports | read/create/update | No finance posting, delete or manage |
| property_officer | property | read/create/update | No finance, delete or manage |
| property_manager | property, billing, finance, reports | read/create/update | No delete/manage; approval remains independent |
| finance_controller | finance, billing, reports | read/create/update | No delete/manage; cannot approve own transaction |
| finance_approver | finance, billing, reports | read/update | Cannot create the transaction it approves; no delete/manage |
| accountant | billing, finance, reports, documents, workflows | read/create/update | Must not approve own posting or reconciliation |
| viewer | reports, documents | read | No mutation |

The module/action grant is not a substitute for object-level permissions, clinical relationship/privacy rules, branch scope or maker-checker. Any new role requires tests for allowed and denied module/action combinations before use.

## 4. Maker-checker

For every sensitive transaction type, test:
- initiator cannot approve, post, release, settle, reconcile, refund, write off, publish or reverse their own transaction;
- creator, submitter, last editor and approver are checked according to the workflow policy;
- changing a submitted transaction invalidates prior approvals;
- approvals are bound to the exact transaction version/amount/allocations being approved;
- rejected, expired, cancelled and superseded approvals cannot be reused;
- concurrent approval attempts produce one valid decision;
- privileged administrators do not bypass separation of duties unless a documented emergency policy applies, with a separate audit trail.

Required transaction families: journals, payment batches, bank reconciliation, refunds/credit notes, payroll, procurement, inventory adjustments/write-offs/transfers, clinical result release, prescriptions/dispensing exceptions, hotel discounts/voids, property lease/rent adjustments and reservation overrides.

## 5. Inventory integrity

Test receipts, issues, transfers, reservations, releases, stocktakes, adjustments, dispensing, returns, expiry, quarantine, recall and reversal.

For each movement assert:
- immutable source reference, actor, organisation, branch, warehouse/bin, item, batch/serial, quantity, unit and timestamp;
- stock ledger and on-hand balances agree;
- available stock = on-hand less active reservations and holds;
- no negative stock unless an explicit, audited policy permits it;
- concurrent requests cannot oversell or double-dispense;
- transfer debits source and credits destination exactly once;
- cancellation releases reservations exactly once;
- reversal creates compensating movements and never deletes history;
- pharmacy dispense consumes the correct batch/expiry and updates COGS/valuation as configured.

## 6. Financial integrity and settlement

Test exact, partial, split, unmatched, duplicate, over-allocated, under-allocated, reversed, refunded, chargeback and balance-mismatch cases.

Assertions:
- every posted journal balances to the smallest currency unit;
- journal lines use valid tenant-owned, postable accounts and authorized branches;
- allocations cannot exceed invoice/payment/statement-line remaining amounts;
- one bank/provider settlement line cannot be matched twice;
- payment, refund, reversal and chargeback have unique source links and idempotency keys;
- settlement evidence matches amount, currency, merchant/account, provider reference and status;
- retries return the original result without another journal or allocation;
- ledger, subledger, invoice, receipt, bank statement and provider settlement totals reconcile.

## 7. Idempotency

Exercise duplicate requests with the same key, same key/different payload, no key, concurrent same-key requests, timeout after commit, retry before commit, and provider callback replay.

The idempotency scope must include organisation, operation/route and key. Persist a canonical request fingerprint and final response/result reference. Same key with a different payload must return conflict. The unique constraint must be enforced in PostgreSQL, not only by an in-process cache.

Apply to registration/provisioning, admissions, patient/guest/tenant creation, reservations, orders, invoices, allocations, payments, refunds, stock movements, webhook events and settlement postings.

## 8. Audit

For successful and failed sensitive actions, verify:
- actor, organisation, branch, role and request/correlation ID;
- action, resource type/ID, timestamp and outcome;
- before/after values or immutable version references;
- initiator, approver, decision, reason and transaction version;
- source evidence/provider reference and idempotency key;
- reversal/cancellation links to the original event;
- denied cross-tenant/branch access and failed approval attempts are recorded without leaking protected data.

Audit writes for a committed business operation must be in the same database transaction. Audit storage must not be editable through ordinary tenant CRUD APIs.

## 9. Healthcare lifecycle

Browser and API tests must cover:
patient registration -> appointment/triage -> consultation/encounter -> clinical orders -> laboratory order/sample/result validation/release -> prescription validation/dispensing -> invoice -> insurance/patient allocation -> payment/settlement -> discharge/closure.

Verify patient identity linkage, clinical access restrictions, consent/privacy rules, branch/department access, independent result release, pharmacist authorization, batch-level stock consumption, billing only for valid billable events, refunds and audit history.

Use synthetic patients only. No real patient information in test fixtures or logs.

## 10. Hospitality and property lifecycle

Hotel: guest -> availability search -> reservation/deposit -> room allocation -> check-in/occupancy -> folio/service charges -> checkout -> invoice/payment/refund/settlement.

Property: property/unit -> tenant/lease -> availability/occupancy -> rent and service charges -> receipts/deposits -> arrears/adjustments -> lease close/refund/settlement.

Test double-booking under concurrent requests, room/unit capacity, branch scope, housekeeping/maintenance readiness, cancellation and deposit refund, split folios, late checkout, rent arrears, deposit liability, and duplicate settlement.

## 11. Payment-provider sandbox acceptance

For each provider, use the provider's official sandbox specification and credentials held only in deployment secrets. Never paste credentials into issues, source files, logs or chat.

M-Pesa acceptance: sandbox STK initiation; signed/validated callback handling as supported by Daraja; merchant/shortcode and checkout/request references; amount/currency; success, failure, timeout and unknown outcomes; duplicate/replayed callbacks; callback arriving before/after client timeout; status query; settlement statement reconciliation; reversal/refund behavior where sandbox supports it.

Card terminal/acquirer acceptance: provider-specific terminal and merchant identifiers; request/response correlation; authenticated callback or status query; amount/currency/terminal match; approval/decline/timeout/unknown outcomes; duplicate callbacks; reversal/refund; settlement file reconciliation. Do not collect PAN, CVV, PIN or track data in OneCore.

No provider is certified until sandbox evidence includes redacted request/response IDs, callback validation result, persisted transaction link, one-time journal effect, reconciliation output and negative/replay tests. Provider sandbox access and test accounts are prerequisites.

## 12. Evidence and release gates

Attach machine-readable test results, commit SHA, schema/migration version, environment identifier, test tenant IDs (synthetic only), test case IDs and reviewer sign-off.

Release sequence:
1. restore GitHub Actions runner and obtain green backend/frontend checks;
2. pass disposable-PostgreSQL tests for tenancy, branch, permissions, concurrency, inventory and finance;
3. pass provider sandbox callback and settlement tests;
4. pass browser end-to-end tests;
5. obtain healthcare and hospitality/property UAT;
6. review production migration, backup and successful restore evidence, monitoring and rollback;
7. promote in an approved release window.

Production database must never be used as a test fixture or target for acceptance tests.
