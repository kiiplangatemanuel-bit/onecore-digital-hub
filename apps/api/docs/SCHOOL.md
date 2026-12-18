# OneCore School Management Foundation

This increment adds a tenant-scoped academic foundation; it is not a complete school
management system and must not be used as a substitute for an institution's approved
student information, statutory reporting or safeguarding processes.

## Delivered

- Academic classes/streams per academic year, optionally scoped to a branch.
- Applicant registration with tenant-unique admission numbers, guardian contact
  fields and an explicit admission transition.
- Tenant-owned CBC subject catalogue.
- Class/subject assessments with maximum score and configurable assessment weight.
- Batch mark entry/update, validation against active class membership and maximum
  score, and immutable marks after publication.
- Organization-configurable grade bands with overlap prevention.
- Controlled publication by a member with organization manage permission.
- Published assessment results with grade and competition ranking (ties share rank).
- Weighted term report-card summaries from published assessments.
- Daily attendance registers with present, absent, late and excused statuses; duplicate
  learner rows are rejected, entries can be corrected for the same learner/date, and
  every batch is audited. Learners must be active and enrolled in the selected class.
- Audit events for admissions, admission, class/subject/assessment creation, mark
  entry, grade-band configuration, publication and attendance recording.
- Migrations `0007_school` and `0013_school_attendance`, API routes under
  `/api/v1/school`, basic workspace at `/school`, and automated model/schema/OpenAPI tests.

## API

- `GET/POST /api/v1/school/classes`
- `GET /api/v1/school/learners`
- `POST /api/v1/school/attendance` (batch upsert by learner and date)
- `GET /api/v1/school/attendance?class_id=1&attendance_date=2026-11-07`
- `POST /api/v1/school/admissions`
- `POST /api/v1/school/learners/{id}/admit`
- `GET/POST /api/v1/school/subjects`
- `GET/POST /api/v1/school/assessments`
- `PUT /api/v1/school/assessments/{id}/marks`
- `POST /api/v1/school/grade-bands`
- `POST /api/v1/school/assessments/{id}/publish`
- `GET /api/v1/school/assessments/{id}/results`
- `GET /api/v1/school/classes/{id}/report-cards?term=Term%201`

All endpoints use active organization membership. Class, learner and assessment
records are tenant-scoped; branch-scoped operations check membership branch access.
Only active learners in the assessment's class may receive marks. Publication
requires manage permission and locks subsequent mark changes.

## Explicit gaps

- Full admissions application/review, document uploads, guardian/teacher/staff
  records, class promotion, attendance notifications/analytics, timetable, curriculum/learning areas,
  CBC strands/outcomes, lesson plans and learning resources.
- Configurable weighted subject aggregation beyond the delivered assessment-weight
  report calculation; term/year grading, grade transitions, moderation, remarking,
  approvals and report-card PDF/transcript generation.
- Tie rules beyond competition ranking, configurable rank groupings (class/stream/
  form/grade), merit lists and publication audience controls.
- Fees, invoicing, receipts, bursaries, boarding, transport, library, discipline,
  health records, parent/learner portals, e-learning and communication.
- Finance integration, M-Pesa collections, statutory data exchange, analytics,
  accessible bilingual full UI, PostgreSQL concurrency testing, security review,
  safeguarding review, performance and pilot UAT.
- Several workflows still need operational hardening and pilot validation. The
  guardian portal is implemented for linked results and fee payments; this is not
  a claim of production readiness.


## Attendance increment — 7 November 2026

The first attendance slice provides a daily class register. `POST /api/v1/school/attendance`
accepts a class, date and batch of learner status entries. Posting validates tenant and
branch access, requires every learner to be active in that class, rejects duplicate
learner IDs in the submitted batch, and upserts a learner's entry for that date. A
learner cannot be moved between classes by a register update. `GET` retrieves the
register for an authorized class/date. The database unique index prevents duplicate
records for a tenant/date/learner. Migration `0013_school_attendance` is reversible.

Tests added: status and duplicate validation, model table contract and OpenAPI route
registration. The attendance increment does not yet include period-by-period attendance,
excused absence approval, guardian notifications, attendance thresholds, analytics,
biometric/device integrations, bulk CSV import or guardian notifications. The `/school` workspace now includes a
class/date register loader, status and note controls, and batch save. It is a basic
staff interface; role-specific approval and parent-facing workflows are not included. CI must
pass the full migration downgrade/upgrade and pytest workflow before this increment is
considered verified.


## Learner promotion and transfer history increment

The learner placement workflow now supports controlled academic-year promotion and
class/branch transfer:

- `POST /api/v1/school/learners/{learner_id}/placements` requires organization
  manage permission, an active learner, an existing source placement and an active
  target class.
- Promotion requires a strictly later academic year. Transfers can move between
  parallel classes in the same year or into a later year; moving backwards in the
  academic calendar is rejected.
- The actor must have access to both source and target branches. The learner's
  current class and branch are updated in the same database transaction that writes
  the append-only placement history and audit event.
- `GET /api/v1/school/learners/{learner_id}/placements` returns chronological
  history with source/target class and year details, subject to access to both
  branches represented in the history.
- Placement history is retained rather than overwriting the previous class link. The `/school` workspace includes a placement form and chronological history viewer.
  Existing attendance rows remain associated with the class in which they were
  originally recorded.

This increment does not implement class capacity/waitlists, guardian consent,
bulk promotion, promotion eligibility rules, transcript migration, fee carry-forward,
or notifications. Effective dates are recorded as administrative history; the API
does not backdate historical attendance or assessment membership. Review the school's
approved promotion policy and safeguarding procedures before production use.


## Advanced School workflow increment — 8 November 2026

The advanced workflow API is registered from `app/api/school_advanced.py` and is
available under `/api/v1/school`. It reuses the existing tenant-owned Record store
for configurable workflow documents and the existing School learner, class,
assessment, mark and enrollment-history tables for core academic entities.

Delivered in this increment:

- Ranking configuration by academic year, optional class and subject, grouping,
  tie method and tie-breaker settings; weighted published-assessment ranking output.
- Draft examination timetables, date/time sessions, publish transition and seating
  plans with duplicate seat/learner rejection and active class-roster validation.
- Assessment moderation decisions with moderator identity and mark references.
- CBC curriculum nodes covering grade, learning area, strand, sub-strand, outcome
  code, outcome description and indicators; learner competency evidence and level.
- Bulk promotion/transfer with active source-class membership checks, year-direction
  rules, explicit skip-ineligible behavior and append-only canonical enrollment history.
- Fee charges, payment receipt with idempotency key, guarded allocation against
  outstanding learner charges, learner statements, arrears and reconciliation totals.
- Guardian-user links with per-learner academic-results and fee permissions only.
  Guardian views expose published results, a fee balance and linked-learner M-Pesa
  payment; attendance, communications and staff/learner records remain unavailable.
- Teacher and staff portals based on linked staff profiles and assigned classes.
- Report-card draft, submit, approve/reject and publish states.
- Downloadable JSON transcripts with SHA-256 digest in the response header.
- In-app guardian notification queue and school dashboard/reconciliation summaries.
- Narrow teacher and guardian organization roles; guardian portal access additionally
  requires an explicit guardian-to-learner link.

New endpoints include:

- `GET/PUT /api/v1/school/advanced/ranking-config`; `GET /api/v1/school/rankings`
- `GET/POST /api/v1/school/exam-timetables`; `POST /api/v1/school/exam-sessions`
- `POST /api/v1/school/exam-timetables/{id}/publish`; seating plan under
  `/api/v1/school/exam-timetables/{id}/sessions/{index}/seating`
- `POST /api/v1/school/assessments/{id}/moderation`
- `GET/POST /api/v1/school/curriculum/nodes`; `POST /api/v1/school/competencies`
- `POST /api/v1/school/promotions/bulk`
- `POST /api/v1/school/fees/charges`; `POST /api/v1/school/fees/payments`;
  `POST /api/v1/school/fees/payments/{id}/allocate`;
  `GET /api/v1/school/fees/learners/{id}/statement`
- `POST /api/v1/school/guardians/links`; `GET /api/v1/school/guardian/portal`
- `POST /api/v1/school/guardian/learners/{id}/payments` for a linked guardian's
  M-Pesa payment against the learner's outstanding balance
- `POST /api/v1/school/staff/profiles`; `GET /api/v1/school/teacher/portal`;
  `GET /api/v1/school/staff/portal`
- `POST /api/v1/school/report-cards`; submit and decision endpoints;
  `GET /api/v1/school/transcripts/{learner_id}`
- `POST /api/v1/school/notifications`; `GET /api/v1/school/dashboard`;
  `GET /api/v1/school/reconciliation`

Verification boundary: the PR adds schema and OpenAPI regression tests and triggers the
repository CI workflow. It must not be called complete or production-ready until the
latest PR-head checks pass and the review closes any security findings.

Known follow-up integration work: notification records are queued in-app; external
SMS/WhatsApp/email delivery requires configured adapters. The transcript is a
downloadable JSON export with integrity digest, not a digitally signed PDF. Guardian
M-Pesa payments require the organisation's configured provider; successful callbacks
remain pending independent settlement reconciliation and staff posting/allocation.
Provider certification, safeguarding review, PostgreSQL concurrency tests and school
pilot UAT remain required before production use.

## Enrolment, verified fee receipts and moderated examination publication

- `POST /api/v1/school/learners/{learner_id}/enrol` places an admitted active learner without a current class into an active class in the same branch. It records the initial enrolment event, academic year, effective date and actor in the tenant-owned school workflow register; placement history includes this initial enrolment.
- Fee receipt creation now starts in `pending_verification`. Non-cash receipts must be independently matched to an imported bank-statement line by amount, date, reference and branch; cash receipts require a different manager to record independent cash-count verification.
- Fee receipts cannot post to the shared GL until independently verified, fully allocated to fee charges, and all allocated charges have themselves been posted to student receivables/revenue. The cash/bank journal line is linked back to the matched statement line.
- `POST /api/v1/school/fees/payments/{payment_id}/post` posts the verified receipt once as debit cash/bank and credit student receivables. It is idempotent and rejects changed account mappings on retries.
- Mark moderation rejects a reviewer who entered any marks being moderated. Assessment publication requires an independent approved moderation decision covering every mark in the assessment.
- Workspace actions expose learner enrolment, admission approval, verified receipt workflows, fee-charge posting, sales-order invoicing, examination moderation and publication.
- Limitations: M-Pesa STK initiation and token-bound callbacks are wired to school fee receipts, but the guardian payment experience still requires configured provider credentials and independent settlement reconciliation before staff can verify and post a receipt. Provider callback certification, full safeguarding UAT and disposable-PostgreSQL concurrency/tenant-isolation acceptance remain required.




## Stage 21 hardening — 24 November 2026

The school fee lifecycle now enforces verification before allocation. A receipt remains
pending until an independent verifier matches non-cash evidence to an imported bank
statement line or independently verifies a cash count. Only a verified receipt can be
allocated to student charges and posted to the shared accounting ledger. The staff
workspace action order follows this sequence.

School dashboard, learner statements and school-wide reconciliation distinguish
verified collections from receipts awaiting verification. Pending receipts are shown
separately and are not reported as collections or as settled cash. Reconciliation
compares verified receipt allocations and exposes the pending receipt count and value.

Report-card approval now rejects the report-card author/submitter, and publication
requires a different actor from the approver. This preserves distinct author,
approver and publisher controls at the API boundary.

Automated regression coverage was added for rejection of allocation on an
unverified receipt and for the pending-versus-verified reporting contract.

**Release boundary:** these source changes are not a production acceptance claim.
CI must pass on the Stage 21 branch. Remaining acceptance includes PostgreSQL
concurrency and tenant/branch negative tests; admissions document/safeguarding
workflow and capacity/waitlist policies; provider-certified M-Pesa/card callbacks
and refunds; bank reconciliation of all fee receipt journals; downloadable
PDF report cards/transcripts; delivery-provider receipts for guardian notifications;
and school pilot UAT. Do not run these tests against production data or enable live
payment collection during acceptance.


## Stage 21 completion implementation — 24 November 2026

Additional API workflows now include:
- Admissions application submission, private malware-cleared evidence references, independent review decisions, capacity-aware waitlisting, waitlist ordering and explicit enrolment into the existing learner/class records.
- Bursary/scholarship/waiver requests and independent approval, fee adjustments with independent approval, and refund request/approval with separate settlement verification.
- Provider-confirmed Daraja STK school fee collections: initiation is persisted before the provider call; only a callback matching token, checkout request, amount, phone and unique receipt marks the receipt verified. Provider success is not inferred from the STK initiation response.
- Daraja B2C refund initiation and callback correlation; successful payouts remain pending ledger posting until a separate finance actor posts the refund reversal.
- Bank statement debit/credit matching to the exact school receipt/refund journal line, and school reconciliation across charge journals, receipt journals, fee allocations, bursary/adjustment movements, refunds, student balances and bank evidence.
- Published report-card PDF and PDF transcript endpoints with private/no-store response headers and a SHA-256 transcript digest.
- Guardian SMS/WhatsApp fan-out through the existing encrypted retrying delivery outbox; provider delivery receipts are queryable by school notification ID. No delivery is marked delivered until the provider receipt callback arrives.

Admission supporting evidence is linked to existing organization-owned ManagedFile objects only when the object is private, malware-cleared, within size/type limits and not deleted. This API does not accept arbitrary public URLs or client-supplied object keys.

**Acceptance still required before production:** run CI on the completion PR; execute PostgreSQL two-tenant/two-branch negative tests and concurrent replay tests; exercise the Safaricom Daraja sandbox with actual callbacks and duplicate/replay/timeout cases; validate bank statement sign/account/reference/date behavior; verify private storage download authorization; test SMS/WhatsApp provider delivery receipts; and complete signed registrar, teacher, bursar and guardian UAT plus safeguarding review. Browser workflows must use the deployed staging API and disposable staging data. No production database or live payment collection is authorized by this change.


Provider callbacks are looked up through `MpesaPaymentIntent` / `MpesaRefundIntent` under the existing `app.provider_callback_token_hash` policy; the callback handler sets a temporary broad branch scope only for that token-bound lookup, then narrows to the intent's tenant and branch before touching the school receipt/refund record.


## Stage 21 completion hardening — 24 November 2026

### Admissions and safeguarding
- Application evidence must be uploaded first to the organization's private managed-file store, malware-scanned, restricted/confidential and within the 15 MB PDF/JPEG/PNG limit.
- Evidence verification is a separate action from upload; the uploader cannot verify their own file.
- Birth-certificate and guardian-consent evidence must be independently verified. A separate safeguarding reviewer must clear the case before approval.
- The approver must differ from the application creator, evidence verifier and safeguarding reviewer. Enrolment is a separate action and cannot be performed by the approver.
- Class capacity is locked during approval/enrolment; the last available place cannot be assigned twice. Waitlist order is priority, then submission time.

### Fees and accounting
- Bursary, scholarship, waiver, adjustment and refund requests require private malware-cleared supporting evidence.
- Assistance and adjustments require independent approval and a previously posted fee charge. Each approval writes a balanced, source-referenced journal to the shared accounting ledger and updates the student receivable in the same transaction.
- Refunds require independent approval, provider-confirmed M-Pesa B2C success or separately verified bank/cash settlement, then a distinct ledger poster. The refund journal restores the student receivable and credits the payout account; cumulative refunds cannot exceed the verified receipt.
- School bank matching requires an unmatched line, same tenant/branch/account, exact positive amount, exact non-empty receipt reference and a settlement date within seven days. Reconciliation exposes verified receipts missing journals, unmatched posted receipts and unmatched incoming statement lines.
- Learner statements include charges, verified and pending receipts, adjustments, refunds and current balances. School reconciliation validates source journals and student receivable totals.

### Academic documents and guardian communication
- PDF report cards and transcripts contain published results only, are streamed as private/no-store attachments and include SHA-256 integrity headers.
- Guardian SMS/WhatsApp delivery uses the encrypted retrying notification outbox. The delivery endpoint reports pending, delivered, partially delivered, failed or in-app-only; queued/accepted is never represented as delivered.

### Acceptance evidence still required
- Run `pytest apps/api/tests/test_school.py` and the backend CI suite.
- Run `pytest apps/api/tests/test_school_postgres_acceptance.py` against a migrated disposable PostgreSQL database named `onecore_test` or explicitly suffixed `_test`, `_staging` or `_acceptance`, with `ONECORE_POSTGRES_ACCEPTANCE_URL` set. This test races two applicants for one remaining class place and requires exactly one enrolment.
- Run the existing PostgreSQL tenant/branch RLS and concurrency acceptance suites. Do not use production credentials or a production database URL.
- Perform browser-to-API-to-PostgreSQL acceptance with two test tenants and at least two branches per tenant.
- Obtain registrar, safeguarding officer, teacher, bursar and guardian UAT sign-off. Verify private evidence access, guardian permissions, published PDF downloads, bank/M-Pesa exceptions and audit history.
- Safaricom sandbox callbacks and settlement statement imports must be tested with provider sandbox credentials. Live transactions remain disabled until explicit release approval.

**Status boundary:** implementation and regression coverage are committed to the Stage 21 completion branch. CI, PostgreSQL acceptance, real provider sandbox callbacks and human UAT are not claimed as passed until their run evidence and sign-offs exist.


### Role-based staging acceptance script (must be signed, not simulated as passed)
| Persona | Required browser workflow | Acceptance evidence |
|---|---|---|
| Registrar | Submit an application, upload scanned birth certificate and signed guardian consent, review the priority waitlist, request missing information, enrol an approved applicant | Application audit trail, private-file access checks, one-place capacity race and learner placement history |
| Safeguarding officer | Independently verify evidence, clear/refer safeguarding review, attempt to approve own uploaded evidence | Self-verification and self-approval denied; only cleared applications can proceed |
| Teacher | Record attendance and marks, submit report cards, download published PDFs/transcripts | Teacher class/branch scope, moderated marks, publication maker-checker, private PDF integrity headers |
| Bursar | Post charges, receive bank and Daraja payments, import bank and Safaricom statements, allocate receipts, approve bursaries/adjustments/refunds, reconcile accounts | Balanced source journals, provider receipt and settlement line, no over-allocation/refund, zero unexplained ledger/student balance differences |
| Guardian | Sign in through linked guardian account, view only linked learner's attendance/results/fees, receive a school notification | Cross-learner and cross-tenant denial, delivery provider receipt, no access to unlinked learner documents |

For each persona capture the test tenant, branch, test account, request IDs, audit event IDs, screenshots, statement/journal references and signed acceptance result. A successful HTTP response alone is not UAT evidence.


## Stage 21 completion controls — 24 November 2026

The completion slice adds the following guarded workflows to the existing API:

- Admission applications, private malware-cleared managed-file evidence, independent
  evidence review, safeguarding clearance/referral, maker/checker admission decision,
  capacity-aware waitlisting and separately authorised enrolment.
- Bursary/scholarship/waiver, credit/debit adjustment and refund requests with private
  evidence. Approval and posting are separate operations; source-linked balanced
  journals update the same learner receivable record.
- Daraja STK callback verification for school fee receipts and Daraja B2C result
  callbacks for M-Pesa refunds. A school M-Pesa receipt must also match an imported
  Safaricom settlement statement before ledger posting; a customer-entered receipt
  reference is not provider proof.
- Bank/card fee receipts must match an imported bank statement line and the posted
  cash journal line. The school reconciliation report exposes unmatched receipt
  lines, missing journals, unmatched incoming statement credits and statement
  closing status. Use the shared
  `POST /api/v1/accounting/bank-statements/{statement_id}/reconcile` operation
  to finalize a statement only after every line is matched and opening/closing
  balances agree with the bank ledger.
- Published report cards and transcripts are downloadable as private PDF responses.
  They contain published results only and include SHA-256 integrity headers.
- Guardian notification events fan out to the encrypted retrying SMS/WhatsApp
  outbox. The delivery endpoint reports provider-confirmed delivered, pending,
  partially delivered, failed or in-app-only state; queue acceptance is not delivery.

### Required acceptance before release

Run backend tests and the admission capacity race against a disposable migrated
PostgreSQL database named for test/staging/acceptance. Run tenant A/B and branch
A/B negative-access checks under the NOBYPASSRLS runtime role. Verify M-Pesa STK
and B2C callbacks plus Safaricom settlement imports using provider sandbox
credentials only. Verify SMS/WhatsApp provider delivery callbacks. Run browser
acceptance against a disposable API/database for registrar, teacher, bursar and
guardian roles, then record school safeguarding and UAT sign-off.

The repository's generic live API smoke test is not a school browser-to-database
acceptance test. Until the above evidence exists, do not mark Stage 21 accepted,
merge the completion PR or promote a deployment. Never use production database
records or live payment transactions for acceptance.


## Verified K–12 student accounts

School admins and registrars can invite an active or enrolled learner's own email
from the learner registry. The invitation expires after seven days and must be
accepted by an account using that same verified email address. The learner record
is linked only when the invitation is accepted; admission numbers and names are
never used as login credentials or for automatic identity matching.

The resulting `school_student` membership can access only its own student portal
and published report-card PDF downloads. The portal returns that learner's class,
published report cards, competency records and attendance. Parent/guardian access
remains separate: guardians can access published results and fee payment only for
learners explicitly linked to their account. Guardian login credentials are separate
from the student's credentials, and personal identifiers or phone numbers are not
used as passwords.

`POST /api/v1/school/learners/{learner_id}/student-invitation` creates the
verified-email invitation. `GET /api/v1/school/student/portal` returns the
self-owned K–12 dashboard. Migration `0181_school_student_identity` adds the
nullable tenant-scoped user link and invitation learner reference. Email delivery
must be configured; invitation creation fails explicitly if it is unavailable.

## Tertiary student portal credentials

Authorised registrars can issue or reset a temporary password for an active
tertiary student with `POST /api/v1/education/students/{student_id}/login-credentials`.
The response contains the temporary password once. Students select the
university/college sign-in option and enter the institution slug, registration
number and temporary password. Registration numbers are resolved only within
that institution; personal identifiers and phone numbers are never used as
passwords.

The first successful sign-in does not create a session. It requires the student
to set a private password through `POST /api/v1/auth/student/password-change`;
the student then signs in again. Existing institution MFA policy applies to that
subsequent login. Migration `0182_tertiary_student_temporary_passwords` adds the
first-login password-change flag. Issuing or rotating credentials increments the
account authentication version and revokes existing sessions.
