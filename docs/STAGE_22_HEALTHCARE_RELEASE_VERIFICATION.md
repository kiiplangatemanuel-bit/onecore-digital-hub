# Stage 22 — Healthcare Release Verification

Date: 24 November 2026
Branch: `fix/stage-22-healthcare-provider-safety`
Base: `b656fcc97ec4a85a4a29928a41799407ae454af7`

## Release status

**Not production accepted.** This report separates source-level controls from evidence that requires disposable PostgreSQL, provider sandboxes, physical analyzers and clinical users. No production database, PHI or live payment transaction was used.

## Verified in source

| Control | Finding |
|---|---|
| Appointment overlap | Appointment creation locks the assigned provider user row before checking overlapping active appointments and inserting the booking. This serializes concurrent bookings for the same provider on PostgreSQL. A concurrent PostgreSQL test is still required. |
| Prescription dispensing | Dispensing locks the prescription row and locks candidate batch rows before decrementing quantities. FEFO order is deterministic (expiry date, then batch ID); insufficient stock raises before commit. Same-prescription and cross-prescription concurrent stock tests are still required. |
| Daraja callback replay | STK callback resolves a token-bound payment intent under row lock, checks checkout/merchant correlation, treats terminal intents as terminal, validates amount/phone and rejects duplicate receipt allocation. Healthcare success creates the payment and shared-GL posting in the callback transaction. Safaricom sandbox execution and statement settlement evidence are not present in this repository snapshot. |
| Analyzer safety | Instrument result ingestion authenticates the instrument key and registration owner, requires current passing QC and calibration, requires an accepted sample, correlates accession and test code, deduplicates analyzer result IDs and queues critical results. Vendor protocol/hardware acceptance and real notification delivery remain outstanding. |
| Healthcare access | Patient operations use tenant membership, branch checks and patient grants in application code. The repository documents restrictive branch RLS migration 0076, but this verification did not execute healthcare table reads/writes under the deployed restricted runtime role. |

## Safety fixes in this branch

- Manual eligibility intake can only be recorded as `pending` or `unknown`; callers cannot submit `eligible` or `ineligible` and have that represented as a payer-verified response.
- Preauthorization decisions now fail closed with HTTP 503 until an authenticated insurer adapter is configured.
- Claim settlement now fails closed with HTTP 503 until payer-confirmed settlement and bank reconciliation are connected. A user-supplied reference cannot create a settlement journal or reduce the patient invoice balance.
- Regression tests cover all three fail-closed paths.

These changes intentionally prevent false insurer verification; they do not constitute a live insurer integration.

## Release blockers and required evidence

### A. PostgreSQL integrity and RLS
- Run two independent PostgreSQL transactions dispensing from the same batch through different prescriptions; assert available stock never becomes negative, total issues equal append-only inventory movements, and exactly one valid invoice/GL posting exists per idempotency key.
- Race two appointment bookings for the same clinician and overlapping interval; assert one succeeds and the other receives conflict.
- Exercise healthcare patients, encounters, appointments, healthcare resources/events, invoices, payments, pharmacy batches/dispenses and laboratory records using the actual restricted runtime role (`NOSUPERUSER NOBYPASSRLS`, not owner/bypass role).
- Prove organization A cannot read/write organization B and branch A cannot read/write branch B, including direct SQL attempts, inserts with forged tenant/branch IDs, updates and deletes. Verify organization-wide/null-branch records only appear where explicitly allowed.
- Verify all relevant tables have enabled and forced tenant RLS, restrictive branch policies where branch-owned, and least-privilege grants. Run clean upgrade, downgrade-to-base and re-upgrade for every Alembic head.

### B. Daraja healthcare STK
- Execute STK initiation against Safaricom sandbox using configured sandbox shortcode, passkey and callback URL.
- Capture successful, failed, timeout, delayed, duplicate and replayed callbacks; verify amount, phone, checkout ID, merchant ID, receipt uniqueness and invoice branch binding.
- Verify callback retry is idempotent and cannot create a second payment or GL journal.
- Import sandbox settlement statement data and reconcile receipt to payment, invoice balance, cash-clearing journal and statement line.
- Keep live transactions disabled until sandbox evidence and operational approval are recorded.

### C. Insurer connectivity
- Select the actual payer(s) and obtain their approved API contract, credentials, test member/policy data, endpoint allowlist, authentication/signature rules and sandbox.
- Implement provider adapters for eligibility, benefits, exclusions, authorization, claim submission, status polling/callback, remittance advice, denial/adjustment and settlement.
- Persist raw provider correlation IDs and signed/verified response metadata with encrypted PHI; enforce idempotency, retries, timeouts, reconciliation and audit.
- Only provider-verified decisions may advance eligibility/preauthorization/claim state. Match remittance to claim, invoice, bank statement and GL before settlement.

### D. Analyzer and critical-result operations
- Obtain instrument manufacturer/model and protocol (e.g. HL7 v2, ASTM or vendor SDK) plus vendor test environment and interface specifications.
- Test instrument credential rotation/revocation, accepted accession, code/unit mapping, duplicate/reordered messages, malformed results, QC expiry/failure and calibration expiry.
- Verify critical values create durable alerts, escalate to on-call clinical roles, record acknowledgement and escalation timestamps, retry delivery, and reconcile delivery receipts. UI/API queue creation alone is not evidence of delivery.
- Complete end-to-end QC and calibration acceptance with laboratory leadership and instrument vendor.

### E. Browser-to-database clinical acceptance
Automate authenticated browser journeys with seeded disposable PostgreSQL data and distinct least-privilege accounts:
- Receptionist: register patient, search only permitted patients, schedule/check in appointment.
- Clinician: review chart, document consultation, create orders and close encounter.
- Nurse: triage, observations, nursing tasks and medication administration workflow.
- Pharmacist: verify prescription, independently verify dispense, FEFO batch decrement, return/reversal and invoice.
- Laboratory technician: accession specimen, custody handoff, QC/calibration, enter and independently validate result, acknowledge critical alert and deliver report.
- Billing officer: issue invoice, collect cash/card/M-Pesa through verified flows, reconcile payments and credit notes.
- Insurance officer: verify eligibility through payer sandbox, request authorization, submit claim, reconcile remittance and settlement.
For every journey, assert database rows, audit events, tenant/branch ownership, stock movements, invoice balances and balanced GL journals. Include negative permission tests and browser refresh/retry/idempotency cases.

## External inputs required

Real insurer integration cannot be implemented against an unnamed payer contract. Real analyzer acceptance requires the selected instrument vendor/protocol. Safaricom sandbox verification requires sandbox credentials and callback reachability. Do not invent provider responses, credentials or clinical sign-off.

## Promotion rule

Do not merge/promote Stage 22 as production-ready until the PostgreSQL/RLS suite, sandbox provider evidence, analyzer acceptance, browser-to-database journeys and clinical/finance sign-offs are attached to the release.
