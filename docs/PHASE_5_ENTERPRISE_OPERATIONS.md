# Phase 5 — Enterprise operations and resilience

**Status:** In progress — implementation baseline documented; device, performance, restore and customer acceptance evidence is still required.  
**Scope source:** `docs/ONECORE_BOS_MASTER_IMPLEMENTATION_BLUEPRINT.md`, P5 — Enterprise operations.  
**Safety boundary:** This phase does not authorize production migrations, production restores, payment transactions, hardware provisioning, paid infrastructure changes or production promotion.

## 1. Objective

Make the existing OneCore platform operable on real customer workstations and mobile devices, resilient during network interruption, recoverable after data loss, and supportable through measured performance/security checks and documented incident procedures.

Preserve the existing topology and contracts:

- One frontend source in root `src/`; `apps/web/` remains generated/synchronized.
- One FastAPI modular-monolith API in `apps/api/`.
- Existing PostgreSQL/Alembic data authority.
- Existing POS offline queue, sync/conflict APIs and local POS bridge.
- Existing backup/restore scripts and CI PostgreSQL restore rehearsal.
- Existing Render/Vercel topology. No new paid services or duplicate databases.

## 2. Existing implementation baseline

The repository already contains substantial Phase 5 software foundations. These are source-level findings, not proof of physical or production acceptance.

| Area | Existing implementation found | Remaining acceptance |
|---|---|---|
| Mobile and responsive UI | Shared responsive frontend and existing route/component tests | Test supported mobile browsers, touch targets, keyboard navigation, zoom/reflow and screen readers on real devices |
| Offline POS | Encrypted IndexedDB queue/session envelope, bounded 24-hour offline lease, service-worker Background Sync where available, foreground/manual retry, FIFO stop-on-conflict behavior | Real browser/device restart, long offline window, clock rollback, token revocation, concurrency and recovery matrix |
| POS conflict handling | Server-side revalidation, idempotent sync, conflict snapshots, supervisor review and no automatic replay of ambiguous payment/sale conflicts | Verify each conflict and supervisor resolution with two branches/tenants and real concurrent stock changes |
| POS hardware | Local bridge, loopback-only listener, exact-origin/key checks, device-scoped API polling, SQLite command journal and uncertain-outcome protection | Certify exact printer/drawer/OS/firmware/bridge combinations in person |
| Card terminals | Provider-specific HMAC/JSON adapter contract and confirmation/reconciliation lifecycle | Acquirer-specific protocol, sandbox credentials, physical terminal and settlement evidence |
| Backup and restore | PostgreSQL archive/checksum tooling and isolated restore rehearsal in backend CI | Restore a selected off-host backup into an isolated recovery target; measure RPO/RTO and verify object/file recovery |
| CI resilience | Backend CI runs bridge tests and a disposable PostgreSQL backup/restore rehearsal | Successful hosted CI execution on the exact release candidate; do not treat empty/runner-failed jobs as passes |

Relevant implementation contracts:

- `apps/api/docs/POS.md`
- `apps/pos-bridge/README.md`
- `docs/HARDWARE_INTEGRATION.md`
- `docs/POSTGRES_BACKUP_RESTORE_RUNBOOK.md`

## 3. Mobile usability and accessibility acceptance

Run the same critical workflows at the following viewport classes: 360×800, 390×844, 768×1024 and 1280×800. Record the actual device, OS, browser and build.

Required workflows:

1. Customer sign-in, MFA challenge and logout.
2. Organization/branch selection and workspace navigation.
3. POS catalog, checkout, receipt and shift close.
4. Approval queue review and decision.
5. Support ticket creation and reply.
6. Document list, preview and download.
7. Administrator read-only inspection and permitted mutation.

For each workflow verify:

- No horizontal page overflow at the target viewport; data tables have an intentional responsive treatment.
- All interactive controls are reachable and operable by keyboard; focus is visible and not trapped.
- Inputs have persistent accessible labels; errors are programmatically associated and announced.
- Dialogs, menus and tabs expose correct accessible names, roles, states and focus behavior.
- Text remains usable at 200% zoom; content reflows without loss of essential actions.
- Contrast is checked against WCAG 2.2 AA; do not infer compliance from theme tokens.
- Touch targets and spacing are usable on the actual device.
- Loading, empty, error, permission-denied and success states remain understandable.
- No sensitive tenant data is exposed in browser storage, page title, URL or public cache.

Record failures with route, viewport, browser/OS, reproduction steps, severity and a screenshot or screen recording with sensitive data removed. Fix source in root `src/`; do not hand-edit the generated `apps/web/` mirror.

## 4. Offline POS and synchronization acceptance

Use isolated test tenants and branches with controlled product stock. Do not test with live tenders or real customer data.

| Scenario | Procedure | Expected result |
|---|---|---|
| Offline queue persistence | Queue multiple sales, close/reopen browser in same profile while offline | Encrypted queue remains available; no plaintext credential/session material is exposed |
| FIFO synchronization | Restore connectivity with multiple queued sales | Transactions are sent in order; processing stops at the first conflict |
| Duplicate replay | Submit the same transaction ID and identical payload more than once | One sale only; replay is idempotent |
| Conflicting replay | Reuse transaction ID with changed payload | HTTP 409/conflict record; no second sale |
| Stock race | Two terminals sell the final units concurrently | Server accepts only valid stock; losing transaction becomes reviewable conflict |
| Closed shift | Queue a sale, close/revoke the bound shift before sync | Sale is rejected/quarantined for supervisor review; no silent posting |
| Device revocation | Revoke device while it is offline, then reconnect | Server rejects further sync; queued records remain available for controlled review |
| Offline lease expiry | Keep device offline beyond its approved lease | No server acceptance beyond lease; cashier must reconnect/re-authenticate |
| Authentication denial | Sync receives 401/403 | Background sync pauses; user must reconnect and authenticate |
| Network loss after commit | Drop connection after server commit but before client acknowledgement | Retry does not duplicate the sale or accounting journal |
| Payment uncertainty | Simulate provider timeout/unknown result | Tender remains unsettled; no automatic duplicate charge/refund |
| Conflict resolution | Supervisor reviews and resolves a conflict | Resolution is audited; it does not automatically replay a queued sale/payment |

Capture API request correlation IDs, transaction IDs, conflict IDs and sanitized test evidence. Never include device tokens, passwords, session cookies or provider secrets.

## 5. Printer, drawer and payment-terminal acceptance

Certify each exact tuple independently:

`device model + firmware + connection + OS + browser/runtime + driver/bridge version`

For printers/drawers, execute the matrix in `docs/HARDWARE_INTEGRATION.md` and record:

- Install, pair, restart, reconnect, unplug/replug and revocation.
- Test receipt, full receipt, long item names, Unicode/Kiswahili, QR/barcode and paper width.
- Paper-out, cover-open, jam, cutter failure, drawer failure, timeout and power loss.
- Network interruption and lost acknowledgement after physical output.
- Duplicate command acknowledgement and bridge restart during an in-flight command.
- Confirmation that a retry cannot silently print a duplicate receipt or pulse the drawer twice.

For card terminals, use the acquirer's approved sandbox and physical device. Verify approved, declined, cancelled, timed-out, unknown/pending, reversed and refunded outcomes; signed callback replay; amount/currency/reference mismatch; and settlement reconciliation to POS and accounting. A generic adapter contract is not certification for a named bank/acquirer.

Do not mark a device/provider as supported until the exact matrix passes and the vendor/acquirer requirements are documented.

## 6. Performance, security and resilience testing

Run against an isolated, production-like staging environment with sanitized fixtures. Agree numeric SLOs before the run; do not invent or backfill targets after seeing results.

Required measurements:

- API latency p50/p95/p99, throughput and error rate for sign-in, POS catalog, checkout/sync, reports and document access.
- PostgreSQL connection pool saturation, slow queries, lock waits, transaction duration and concurrent stock/shift operations.
- Frontend route load, JS bundle size, interaction responsiveness and mobile network behavior.
- Worker/bridge queue depth, oldest-item age, retry count, dead-letter/uncertain outcomes and recovery time.
- Resource saturation, restarts, health/readiness behavior and dependency outage handling.

Security/resilience scenarios:

- Cross-tenant and cross-branch reads/writes/exports/jobs are denied.
- Expired/revoked user sessions and POS device credentials are denied.
- Replay, duplicate idempotency keys and malformed payloads do not create duplicate financial or stock effects.
- Provider callback signature, timestamp, replay and amount/currency validation reject invalid events.
- API, database, email/provider and local bridge interruptions produce bounded retries and visible failures.
- Restore and restart do not lose or duplicate committed operations.

Attach the exact tested commit, environment, fixture description, command, duration, concurrency, result summary and sanitized logs. Do not run destructive load or failure-injection tests against production.

## 7. Disaster recovery and operational readiness

Follow `docs/POSTGRES_BACKUP_RESTORE_RUNBOOK.md`. A valid drill must:

1. Select an existing encrypted off-host backup and verify its SHA-256 manifest before restore.
2. Restore only into a newly created, empty, isolated recovery target. Never use production as the target.
3. Provision the required least-privilege roles and validate Alembic revision, RLS/FORCE RLS, grants and required tables.
4. Start the API against the isolated target and verify readiness, authentication/MFA, tenant isolation, representative business workflows and accounting balance checks.
5. Verify object/file references and recoverable object storage separately; a PostgreSQL dump alone is not a full platform recovery.
6. Record backup timestamp, archive digest, restore target identifier, drill start/end, measured recovery point and recovery time, test results, operator and reviewer.
7. Keep the recovered environment isolated until a named approver accepts the evidence.

Set RPO and RTO with the business owner before the drill. Report measured values; do not claim an objective was met unless an approved target exists and the measurement supports it.

Maintain incident runbooks for API outage, database unavailability, suspected credential/device compromise, POS offline backlog, provider callback uncertainty, failed backup/restore and bad release rollback. Each runbook must name an owner, severity/notification path, containment steps, evidence to preserve, recovery steps and post-incident review.

## 8. Acceptance evidence register

For every evidence item record:

- Exact commit SHA and PR/release reference.
- Environment and sanitized test-data boundary.
- Device/browser/OS/provider versions where applicable.
- Test operator and independent reviewer.
- Procedure, expected result, actual result and pass/fail/blocked status.
- Evidence reference (CI run, sanitized log, screenshot, recording or signed UAT).
- Measured RPO/RTO and performance results where applicable.
- Known limitations, rollback plan and follow-up owner.

Use only these states: **Not assessed**, **In progress**, **Blocked**, **Implemented — unverified**, **Verified in staging**, **Accepted for production**.

## 9. Phase 5 exit gate

Phase 5 can be accepted only when all are evidenced:

- Mobile usability and accessibility checks pass on the supported device/browser matrix.
- Offline POS restart, FIFO, idempotency, conflict, revocation, expiry and recovery tests pass.
- Each advertised printer/drawer model and card provider passes its own physical/provider acceptance matrix.
- Performance targets are approved and measured; security/resilience tests pass.
- A selected off-host backup is restored in isolation, with measured RPO/RTO and application-level verification.
- Incident runbooks have named owners and have been exercised.
- Customer UAT is signed by the relevant organization representative.
- The exact release candidate has successful frontend/backend CI and deployment/rollback evidence.

**Current decision: Implemented — unverified.** The source contains major offline POS, bridge and backup/restore foundations, but this repository change cannot physically certify hardware, prove customer UAT, measure production SLOs or attest to a production recovery drill. Do not promote or advertise Phase 5 as accepted until the exit gate is complete.
