# HR and Payroll domain API

This implementation replaces the former HR/Payroll scaffold with the first database-backed domain slice.

## Implemented
- Tenant- and branch-scoped employee profiles with unique employee numbers, a validated link to active organization department records, job title, same-branch or organization-wide reporting-manager assignments with cycle prevention, monthly base salary, recurring allowance/benefit components, pension contribution, scheduled daily minutes and configured contractual workdays per month, optional employer-configured overtime multiplier and controlled draft/approval/active/probation/leave/suspension/resignation/termination/retirement/archive lifecycle.
- Employee directory responses mask base salary, recurring allowances/benefits, pension and overtime compensation from general manager, branch-administrator and accountant read roles; only designated HR, payroll and organization-administration roles receive compensation fields. Tax profiles have a separate role allowlist.
- Leave requests with employee/branch ownership checks, decision audit events and requester-versus-approver separation.
- Daily attendance submissions with timezone-aware clock timestamps, break and scheduled-minute validation, derived worked/overtime minutes, tenant/branch scope, idempotent retries, one record per employee/day, and independent HR approval/rejection.
- Versioned statutory rule sets with effective dates, progressive PAYE bands, resident personal relief, pension deduction limit, NSSF contribution tiers, SHIF rate and minimum, employee/employer Housing Levy rates, insurance relief rate/cap, mortgage-interest cap and post-retirement medical-fund cap.
- Rule-set submission and independent approval. Activation is blocked when an active rule set overlaps the proposed effective date range.
- Official HTTPS source references are required for KRA, NSSF and SHA. The API validates the official host names and evidence metadata; it does not scrape or independently certify the contents. An authorized reviewer must check the source publications and dates before activation. No statutory rates are shipped as defaults.
- Monthly payroll runs use only an approved rule set covering the entire month and active employees in the selected tenant/branch/currency.
- Gross pay includes configured recurring allowances and benefits. Base salary, recurring components and employee pension are prorated by eligible calendar days for hires/terminations during the month.
- Approved attendance overtime minutes are included only when both an explicit employer-approved overtime multiplier and the employee's contractual scheduled workdays per month are configured. Hourly pay uses the employee's monthly base salary, scheduled daily minutes and contractual workdays; no 26-day divisor is assumed.
- Approved unpaid leave is prorated into a gross-pay deduction for the days overlapping the payroll month. Pending/rejected leave and unapproved attendance do not affect payroll. The calculation snapshot records overtime minutes/earnings and unpaid-leave days/deductions.
- One-off earnings and deductions are submitted with an effective date, reason and idempotency key, then independently approved/rejected by HR. Only approved, unassigned adjustments in the payroll period are applied once; earnings enter taxable gross pay and deductions reduce net pay after statutory deductions. Each item and its reason are retained in the immutable payslip snapshot.
- PAYE is progressive over configured bands after eligible configured deductions and resident personal relief. Employee tax profiles support evidence-referenced insurance premiums, mortgage interest, post-retirement medical fund contributions and PAYE-exempt allowance/benefit components. NSSF is calculated by configured tiers; SHIF, its minimum and Housing Levy use effective-dated configured values. Relief caps are persisted in the approved rule-set snapshot, not hardcoded in the calculation engine.
- Draft payroll calculation snapshots and individual payslip snapshots are persisted. Every organisation requires independent maker-checker approval, including when the preparer is an organisation administrator. Preparers, submitters and approvers cannot authorize their own payment or accounting actions. Organisations must assign a second authorized user for approvals; payment references are confirmations only and do not initiate transfers.
- Idempotency key on payroll run creation; database uniqueness for employee numbers, rule versions, payroll idempotency keys and one payslip per employee per run.
- Payroll-to-accounting mapping validates expense, liability and bank account types against the tenant chart of accounts.
- Approved payroll posts a balanced accrual journal: gross earnings and employer contributions are debited; net pay and statutory/pension liabilities are credited.
- External payment confirmation creates a separate settlement journal debiting net payroll payable and crediting the configured bank account. It records the supplied payment reference and does not initiate a transfer.
- Payroll accrual journals can be reversed before payment with a reason; the original run is marked cancelled and the period may be recalculated under a new idempotency key. The reversal itself is an immutable posted journal.
- Tenant/branch permission checks and audit events for employee, leave, rule-set and payroll lifecycle actions.

## API paths
- `GET/POST /api/v1/hr/employees`
- `POST /api/v1/hr/employees/{employee_id}/employment-status`
- `GET/PUT /api/v1/hr/employees/{employee_id}/tax-profile`
- `GET/POST /api/v1/hr/self-service/offboarding`
- `POST /api/v1/hr/employees/{employee_id}/offboarding`
- `POST /api/v1/hr/offboarding/{record_id}/decision`
- `POST /api/v1/hr/offboarding/{record_id}/complete`
- `POST /api/v1/hr/employees/{employee_id}/leave`
- `GET /api/v1/hr/leave-requests`
- `POST /api/v1/hr/leave-requests/{request_id}/decision`
- `GET /api/v1/hr/attendance`
- `POST /api/v1/hr/attendance`
- `POST /api/v1/hr/attendance/{attendance_id}/decision`
- `GET /api/v1/hr/payroll-adjustments`
- `POST /api/v1/hr/employees/{employee_id}/payroll-adjustments`
- `POST /api/v1/hr/payroll-adjustments/{adjustment_id}/decision`
- `GET/POST /api/v1/payroll/rule-sets`
- `POST /api/v1/payroll/rule-sets/{rule_set_id}/submit`
- `POST /api/v1/payroll/rule-sets/{rule_set_id}/approve`
- `GET/POST /api/v1/payroll/runs`
- `POST /api/v1/payroll/runs/{run_id}/submit`
- `POST /api/v1/payroll/runs/{run_id}/approve`
- `POST /api/v1/payroll/runs/{run_id}/mark-paid`
- `GET /api/v1/payroll/runs/{run_id}/payslips`
- `GET/PUT /api/v1/payroll/accounting-mapping`
- `POST /api/v1/payroll/runs/{run_id}/post-to-accounting`
- `POST /api/v1/payroll/runs/{run_id}/reverse-accounting-journal`

## Bulk payroll payslip email distribution

- Payroll preparation accepts either an explicit employee ID list or `all_eligible: true`. The all-eligible mode snapshots every active/probation/leave employee (and employees whose termination falls within the period) in the selected branch/currency into one payroll run, capped at 2,000 employees. A branch-scoped administrator must select their branch.
- One payroll run creates one immutable payslip snapshot per included employee. Payroll submission and independent approval remain mandatory before email generation or distribution.
- `POST /api/v1/payroll/runs/{run_id}/payslips/send` queues a separate, employee-specific PDF attachment to the email address on the employee record only when it matches an active OneCore account with active membership in the same organisation. Employees who lack a linked account/email or have disabled email notifications are reported as skipped.
- The send action is idempotent per payroll run and payslip. Repeated clicks do not enqueue duplicate emails. Failed deliveries can be requeued individually through `POST /api/v1/payroll/runs/{run_id}/payslips/retry-email` with `payslip_id`.
- `GET /api/v1/payroll/runs/{run_id}/payslips/email-status` reports per-employee queued/sending/failed/accepted status. The existing dedicated email worker sends the encrypted attachment through the configured Resend provider with bounded retries. Provider acceptance is not proof of inbox delivery; provider delivery/bounce webhooks remain separate.
- PDF content is rendered from the immutable approved payslip snapshot and is never shared as one combined attachment between employees. The worker receives only encrypted email payloads and does not gain direct payroll-table or production-database access beyond its existing outbox role.

## Calculation and release limitations
This slice is not yet a production compliance certification. The calculation supports monthly salary/allowances/benefits, evidence-referenced PAYE-exempt components, configured pension, PAYE reliefs/deductions, NSSF, SHIF and Housing Levy. Approved overtime requires employee-specific contractual workdays and multiplier configuration. Statutory rule values and source evidence still require independent HR/finance verification for each effective period. Shift differentials, statutory authority filing/remittance integrations, provider-side payroll transfers, payroll payment reversals and multi-period payroll frequencies remain release dependencies. The accrual journal, pre-payment accrual reversal and externally confirmed net-pay settlement journal are implemented; direct money movement is not.

Approved offboarding stores a planned final working date before final payroll is calculated, so payroll prorates the final period without prematurely deactivating the employee. Completion requires a payroll run covering the final date, a paid/settled payment-batch item for positive net pay, leave-balance sign-off, asset-return evidence where applicable and final-document reference. Only then is the employee moved to resigned/terminated/retired and the matching organization membership deactivated; the shared user identity and other organization memberships are preserved.

Before production use, OneCore must run the full migration chain through `0129_hr_employee_department` against an isolated PostgreSQL database, validate rule sets against current official publications and effective dates, execute payroll parallel runs/UAT, and obtain finance/HR sign-off.


## Integration reconciliation (legacy HR PR #69)

The former integration branch `feature/hr-payroll-runs` accumulated unrelated Healthcare, Pharmacy/Lab, SACCO, School and CRM changes and was based on an older application architecture. It must not be merged wholesale into `main`.

The current `main` HR domain is the canonical implementation. It uses `app/core/hr_payroll_models.py`, `app/api/hr_payroll.py`, migration chain `0037–0043`, and the Finance/HR payroll workspace. The legacy PR's separate `HRPayrollProfile`, `HRPayrollRun`, `HRPayrollLine` and generic-record payment implementation are not copied because they duplicate or conflict with the current tenant-scoped payroll model and its immutable calculation/payslip snapshots.

| Legacy PR #69 scope | Current canonical status |
| --- | --- |
| Employee directory and employment lifecycle | Implemented in the current HR API and workspace, including termination controls |
| Leave requests and independent decisions | Implemented in the current HR API |
| Attendance capture and approval | Implemented; approved overtime and unpaid leave feed payroll calculations |
| Kenya statutory PAYE, NSSF, SHIF and Housing Levy rules | Implemented as effective-dated, separately approved rule sets; official-source validation and HR/finance sign-off remain release gates |
| Payroll preparation, approvals and payslips | Implemented with immutable calculation snapshots and maker-checker controls |
| Payroll accounting accrual and reversal | Implemented with balanced journals and controlled pre-payment reversal |
| One-off earnings and deductions | Implemented on the current canonical domain in migrations 0043–0044 with independent approval, immutable payslip snapshots and accounting liability mapping |
| Legacy payment batches and bank reconciliation | Legacy generic-record implementation not transplanted; a new canonical payment-batch and bank-reconciliation workflow is implemented in migration 0042 against PayrollRun/PayrollPayslip |
| Inherited Healthcare, Pharmacy/Lab, SACCO, School and CRM files | Excluded from HR integration; they must be delivered and reviewed through their own module branches |

This payment-batch implementation is a new, focused change against the canonical payroll domain. It does not copy the legacy generic-record payment tables or claim to initiate bank transfers. External payment references are supplied after funds have been sent through an independently operated bank/provider channel.


## Payroll payment batches and bank reconciliation (migration 0042)

- Create a payment batch from approved, positive-net payroll runs that have posted accrual journals and no settlement/reversal. Currency must be consistent. Each payroll run can be reserved by only one batch.
- Batch creation is idempotent by organization and caller-supplied key. The batch captures run IDs, branch, currency and net amount; item amounts are not recalculated from employee records.
- Batch submission and approval are separate actions. The approver must differ from both creator and submitter. Only the payroll payment role can record settlements, and the payment authorizer must differ from creator, submitter, approver and the accounting journal poster.
- Settlement supports partial batches. Each run receives its own external payment reference and balanced settlement journal. The API records confirmation only; it does not initiate a bank, M-Pesa or other provider transfer.
- Import bank statement lines as structured rows from a bank export. Exact reference, amount and currency matches are automatic; ambiguous or unmatched lines remain visible as exceptions. A finance reviewer can manually resolve an exception only when amount and currency exactly match a paid batch item, with a required audit note.
- A statement line and a payroll batch item can each be reconciled only once. Duplicate statement fingerprints are rejected. Cross-organization data is not visible or matchable.
- API paths: `GET/POST /api/v1/payroll/payment-batches`, `POST /api/v1/payroll/payment-batches/{id}/submit`, `POST /api/v1/payroll/payment-batches/{id}/cancel`, `POST /api/v1/payroll/payment-batches/{id}/approve`, `POST /api/v1/payroll/payment-batches/{id}/settlements`, `POST /api/v1/payroll/bank-statements/import`, `GET /api/v1/payroll/bank-statements`, and `POST /api/v1/payroll/bank-statements/{id}/resolve`.


## One-off payroll adjustments (migrations 0043–0044)

- `payroll_adjustments` stores tenant/branch-scoped employee earnings and deductions with effective dates, reasons, idempotency keys and submitter/decision audit fields.
- Adjustment submitters cannot approve or reject their own requests. Only pending requests can be decided; approved/rejected/applied states are explicit.
- Payroll calculation locks eligible approved adjustments for the period and employee, includes earnings in gross/taxable pay and deductions after statutory deductions, and marks each adjustment applied to the resulting payroll run in the same transaction.
- Immutable payslip snapshots include adjustment IDs, types, amounts, effective dates, descriptions and reasons.
- Pre-payment accrual reversal releases adjustments back to approved/unassigned state for a corrected payroll run. Paid runs cannot use this reversal path.
- A one-off deduction is posted to a separate liability account. Posting is blocked until Finance maps an active tenant-owned liability account; the journal remains balanced.
- Migration 0043 adds the adjustment table after payment-batch migration 0042. Migration 0044 adds the optional other-deductions liability mapping. Both migrations are reversible and included in the migration upgrade/downgrade CI workflow.


## Statutory returns and remittance settlement (PR #123)

Statutory remittance batches can now be prepared from approved payroll runs with posted, unreversed accrual journals. Employee-level PAYE, employee/employer NSSF, SHIF, employee/employer Housing Levy and employee pension schedules are retained as a return snapshot. Preparation, submission, independent approval and payment recording are separated by role; re-used payroll runs and payment references are rejected. Recording an externally confirmed payment posts a balanced statutory-liability/bank journal. The return endpoint is a calculation schedule only: KRA/NSSF/SHA filing, authority acknowledgements, provider credentials and direct bank/M-Pesa payment execution are not included or certified. Validate rule rates and filing formats against current official publications and retain authority receipts separately.


## Independent approval and segregation of duties

- No user may approve or reject their own leave, statutory payroll rule set, payroll run, attendance record, payroll adjustment or payment batch, regardless of organization role or tenant size.
- Payroll preparers, submitters and approvers cannot post the same run's accounting journal, authorize its payment instructions, or confirm its bank settlement.
- A second authorized organization member is required to complete approval workflows. This prevents organization-admin privilege from bypassing financial controls.

## HR workforce lifecycle extension (migration 0098)

The HR workspace now includes tenant- and branch-scoped lifecycle records for:
- Recruitment and applicant tracking: application, screening, shortlist, interview, offer, hire, rejection and withdrawal stages. An offered candidate can be converted into an employee record; this also creates the onboarding checklist and links the candidate to the employee profile.
- Employment contracts: draft, signature, active, renewal, expiry and termination stages.
- Onboarding: task/document readiness and completion stages.
- Workforce shifts: draft, publish, assignment, completion and cancellation.
- Performance reviews: self-assessment, manager review, calibration, acknowledgement and closure.
- Training: planned, enrolment, progress, completion/failure and cancellation.
- Disciplinary cases: investigation, hearing, decision, warning, appeal and closure.
- Statutory filing records for KRA, NSSF and SHA, with explicit review, approval, submission, acceptance/rejection, payment and reconciliation states.
- External payment instruction lifecycle with separate approval and payment-operator roles.

These records are append-audited and lifecycle changes require a reason. No general update/delete endpoint is exposed. Filing and payment approvals enforce separation from the creator. The API generates a statutory package from an approved/paid payroll run using persisted payslips:
- `POST /api/v1/hr/statutory-filings/from-payroll/{run_id}` with `{"authority":"KRA"}`, `NSSF` or `SHA`.
- `GET /api/v1/hr/workforce/statutory-filings` and `POST /api/v1/hr/workforce/statutory-filings/{id}/transition` to manage its review/submission record.
- Other lifecycle collections are available under `/api/v1/hr/workforce/{candidates|contracts|onboarding|shifts|reviews|training|disciplinary|statutory-filings|payment-instructions}`.

Employee self-service:
- `GET /api/v1/hr/self-service/me` resolves the employee by the authenticated account email and active organisation; clients cannot supply another employee ID.
- `GET /api/v1/hr/self-service/payslips` returns only the linked employee's payslips from approved or paid payroll runs.
- `GET /api/v1/hr/self-service/payslips/{payslip_id}.pdf` returns a private, no-store PDF only for the authenticated employee, only within their active organisation/branch, and only after the payroll run is approved or paid.
- `GET/POST /api/v1/hr/self-service/leave` lists and submits leave requests for the linked employee without accepting a client-supplied employee ID.
- `POST /api/v1/hr/self-service/requests` submits an employee request into the HR workflow queue.

The guided workspace is available at `/app/hr-workforce` and linked from the HR module.

Recruitment and contract controls added in the current implementation:
- Candidate interviews can be scheduled only for shortlisted/in-interview candidates. Interview times must be future and timezone-aware; meeting links must use HTTPS.
- `GET /api/v1/hr/workforce/interviewers` returns only active, authorized interviewer memberships in the selected organisation and branch scope. Scheduling revalidates every interviewer and serializes on interviewer membership rows to prevent concurrent double-booking at the same time.
- `POST /api/v1/hr/workforce/candidates/{id}/interviews` stores the panel, schedule, meeting details and status in the candidate record, writes an audit event and queues notifications for interviewers.
- `POST /api/v1/hr/workforce/candidates/{id}/interviews/{interview_id}/outcome` is limited to an assigned interviewer or HR administrator; stale, already-completed and out-of-scope outcomes are rejected. The recruiting record creator receives an outcome notification.
- Hiring an offered candidate creates the employee profile, employee-visible onboarding checklist and an inactive draft contract in the same transaction. The contract is not activated automatically.
- `POST /api/v1/hr/workforce/contracts/{id}/signature` records HTTPS signed-document evidence, signer and timezone-aware signature time. The contract lifecycle refuses activation until this evidence exists.

### External integration release gate

The statutory package and payment-instruction workflows are integration-ready records, not proof of electronic filing or money movement. KRA iTax, NSSF, SHA and bank/M-Pesa integrations require the organisation's approved provider contract/API specification, sandbox credentials, callback/signature details, settlement account configuration and authorised production secrets. No provider endpoint, credentials, filing acceptance, transfer or settlement is fabricated by this implementation. Until those provider details are supplied and sandbox callbacks are tested, filing submission and payment confirmation must be recorded against genuine external receipts/references by an authorised operator. The payroll engine does not silently transfer funds.

### UAT and deployment gate

Migration 0098 and the new API/UI tests must pass on a disposable PostgreSQL database with the same RLS/runtime-role configuration as production. UAT must include two organisations and multiple branches; recruitment-to-hire; contract signature and renewal; onboarding tasks; shift assignment and attendance/payroll handoff; employee self-service with cross-employee denial; performance/training/disciplinary approvals; statutory package reconciliation to payslips; maker-checker denial; payment instruction role checks; audit immutability; and tenant/branch isolation. No production migration is authorised by this PR.


## Kenya statutory reference set for 2026 (validation evidence)

The payroll engine remains configuration-driven: do not install these figures as silent defaults. The following official publications were checked on 18 November 2026 and are suitable references for a separately approved 2026 rule set:

- **PAYE:** KRA's PAYE page publishes monthly bands of KES 24,000 at 10%, next KES 8,333 at 25%, next KES 467,667 at 30%, next KES 300,000 at 32.5%, and income above KES 800,000 at 35%; resident personal relief is KES 2,400/month. It also identifies SHIF and employee Affordable Housing Levy as deductions in arriving at taxable employment income and pension/NSSF deduction limits. Source: https://www.kra.go.ke/individual/filing-paying/types-of-taxes/paye
- **NSSF Year 4 (2026):** NSSF's 18 February 2026 employer notice sets the lower earnings limit at KES 9,000, upper earnings limit at KES 108,000, and employee/employer contribution at 6% in each tier. Maximum employee contribution is KES 6,480 and maximum employer contribution is KES 6,480 per month. Source: https://www.nssf.or.ke/notice-to-employers-year-4-2026-nssf-contribution-rates and notice image https://www.nssf.or.ke/wp-content/uploads/2026/02/Notice.png
- **SHIF:** Social Health Insurance (General) Regulations, 2024, regulation 17, sets salaried household contributions at 2.75% of gross salary/wage, minimum KES 300/month, payable by the ninth day of each month. Source: https://health.go.ke/sites/default/files/2024-01/Social%20Health%20Insurance%20%28General%29%20Regulations%2C%202024.pdf
- **Affordable Housing Levy:** KRA states employee and employer each pay 1.5% of gross monthly salary. KRA defines the base as basic salary plus regular cash allowances, excluding non-cash benefits and irregular payments such as bonuses and terminal dues. The payroll engine therefore snapshots a distinct AHL base from prorated basic salary less unpaid-leave salary, plus regular recurring cash allowances; it excludes non-cash benefits, overtime and one-off earnings. Source: https://www.kra.go.ke/news-center/public-notices/2099-collection-of-the-affordable-housing-levy-2 and https://www.kra.go.ke/news-center/public-notices/1979-affordable-housing-levy-ahl

Regression tests cover the 2026 NSSF tier ceiling, SHIF minimum, PAYE progressive bands, personal relief, taxable-pay deductions and employer liabilities. These tests validate arithmetic against the published reference values; they do not replace approval of a tenant's source-backed rule set or certify external filing. The statutory rule set must retain the publication title, URL, effective date, checked date, approver and approval timestamp.
## Evidence-based payroll settlement

A typed payment reference is not proof of payment. POST /api/v1/payroll/runs/{run_id}/mark-paid is retained only as a deprecated endpoint and returns HTTP 409. Payroll accrual posting creates a pending_approval general-ledger journal; an independent finance reviewer must approve that journal before payment settlement.

Payment batches have distinct instruction and confirmation phases. POST /api/v1/payroll/payment-batches/{batch_id}/settlements records submitted payment instructions only and does not mark payroll paid or create a settlement journal. An imported payroll bank statement must exactly match the submitted instruction reference, amount, currency and configured payroll bank account. Only then can the API mark the item/run paid and create the balanced net-payable-to-bank settlement journal using the statement transaction date.

The settlement check revalidates the approved payroll run, posted accrual journal, active bank/payable accounts, batch state, run amount/currency, tenant and branch scope, duplicate statement linkage, open accounting period, and separation of payroll preparer, submitter, approver, accounting poster and payment confirmer. A single-active-administrator exception remains explicitly audited. Partial batches stay partially paid until all items are confirmed. This workflow records evidence; it does not initiate bank or mobile-money transfers.

## Structured recruitment interviews and evaluations (migrations 0101 and 0103)

The recruitment lifecycle now has dedicated relational records for interview scheduling, panel assignment, independent interviewer evaluations and criterion-level scores. This is intentionally separate from the legacy candidate workflow payload.

- Schedule first-round, technical, panel and final interviews against an organisation-owned candidate record.
- Interview timestamps must include an explicit offset and retain the named time zone. Candidate and interviewer overlapping bookings are rejected. Candidate-row and interviewer-user locks serialize competing booking attempts.
- Every interviewer must be an active member of the same organisation and have access to the candidate branch.
- Each assigned interviewer may submit one independent evaluation. Evaluations are immutable after submission and include weighted criterion scores (0–5), evidence, strengths, weaknesses, feedback and recommendation.
- The overall score is calculated server-side as the weighted average. Duplicate criteria, invalid scores, duplicate panelists and duplicate interviewer submissions are rejected.
- HR-authorized users can retrieve consolidated panel evaluations. Tenant and branch RLS is enforced on all four new tables; the API table guard requires FORCE RLS.
- API paths: `POST /api/v1/hr/workforce/candidates/{candidate_id}/interviews`, `GET /api/v1/hr/workforce/candidates/{candidate_id}/interviews`, `POST /api/v1/hr/interviews/{interview_id}/evaluations`, and `GET /api/v1/hr/interviews/{interview_id}/evaluations`.

Migrations 0101 and 0103 is additive and reversible. It has not been applied to production. Run the full migration chain and PostgreSQL RLS tests on a disposable/staging database before release.


## Structured onboarding and employee access gate (migration 0102)

Recruitment hiring now creates an employee profile in `pending_onboarding` status, not active status. A relational `hr_onboarding_tasks` checklist is created for contract approval/acceptance, identity and employment documents, bank/payment details, tax/statutory information, department/branch/manager assignment, equipment issuance, system-account provisioning, policy acknowledgement and induction/training. These tasks are tenant- and branch-scoped, individually auditable and protected by PostgreSQL RLS.

HR users complete each task with a note and optional private evidence reference. A different authorized HR administrator must activate the employee after every required task is complete. The self-service identity lookup only resolves active employee profiles, so an applicant cannot use leave, request or payslip self-service before independent activation. Terminated employees remain excluded. Migration 0102 is additive and reversible; do not apply it to production before staging migration and RLS verification.


### Interview conflict-of-interest control (migration 0103)

Interview panelists can declare a conflict of interest with a reason. An authorized HR officer can also record a declaration on a panelist's behalf. The declaration is tenant/branch scoped and audited; a recused panelist cannot submit an evaluation. Rescheduling revalidates that every assigned interviewer remains an active organisation member with access to the interview branch. Conflict declarations are retained on the panelist record and are not editable through the candidate or evaluation interfaces.


## Recruitment offers and applicant acceptance (migration 0104)

Recruitment offers are created through the typed candidate-offer endpoint. The offer captures position, department, salary and currency, employment type, benefits, branch/manager assignment and a validity date. Applicant offer lookup matches the authenticated account email to the candidate application email and returns only that applicant's outstanding offers. Acceptance and decline require the same authenticated email; decline requires a reason. HR can withdraw an outstanding offer with a reason. Declined/withdrawn candidates can be returned to interview for a revised offer. Acceptance requires a traceable acceptance note/reference; this records an authenticated acceptance event, not a certified electronic signature. Offer terms are persisted in the typed, tenant- and branch-scoped `hr_job_offers` table, not a generic JSON workflow record.

An offer being issued does not create an employee. Generic candidate status transitions cannot set `offer_accepted`. The hiring endpoint requires both the dedicated accepted candidate state and a persisted accepted offer record, and creates the employee in `pending_onboarding`. Employee access remains disabled until required onboarding tasks are completed and independently activated.

API paths:
- `POST /api/v1/hr/workforce/candidates/{candidate_id}/offers`
- `GET /api/v1/hr/self-service/offers`
- `POST /api/v1/hr/self-service/offers/{offer_id}/accept`
- `POST /api/v1/hr/self-service/offers/{offer_id}/decline`
- `POST /api/v1/hr/workforce/offers/{offer_id}/withdraw`
- `POST /api/v1/hr/workforce/candidates/{record_id}/hire`



## Employee lifecycle, attendance and leave acceptance

The employee lifecycle is deliberately gated and auditable:

1. HR creates a draft employee profile with a unique tenant employee number, active
   department reference, valid branch and reporting-manager relationship. Compensation
   fields are visible only to the HR/payroll role allowlist.
2. The employee is submitted for independent review. Activation cannot be performed
   by the preparer and follows the allowed employment-status transition graph.
3. Recruitment offers require authenticated applicant acceptance before hire. Hire
   creates a `pending_onboarding` employee and the relational onboarding checklist.
   Employee self-service remains unavailable until all required onboarding tasks are
   completed and a different HR approver activates the employee.
4. Contracts move through draft, signature and activation states with evidence and
   audit history. Renewal, suspension, resignation and termination use controlled
   transition/offboarding workflows; offboarding cannot complete until final payroll,
   leave balances, assets and final documents have been reviewed.
5. Attendance is recorded per employee/day with timezone-aware clock times, break and
   schedule validation, idempotency and derived ordinary/overtime minutes. HR approval
   or rejection is a separate action; unapproved attendance is not included in payroll.
6. Leave is requested for an active linked employee and branch, checked for valid
   dates and overlap, and decided by an independent authorized approver. Approved
   unpaid leave affects payroll only in the applicable period; pending/rejected leave
   does not alter payroll calculations.
7. Payroll uses only approved attendance, approved leave and a currently effective,
   independently approved statutory rule set. Payroll approval, accounting posting,
   payment instruction and bank settlement are separate maker-checker stages.

The guided HR workspace at `/app/hr-workforce` provides recruitment, interview,
offer acceptance, contracts, onboarding, shifts, performance, training, discipline,
statutory filing and employee self-service flows. The HR module workspace provides
employee profiles, employment status, leave, attendance approvals, payroll runs,
payment batches, bank reconciliation and payroll accounting actions. Employees submit
leave from their employee record action; the Leave Requests resource is the review queue.

## HR release gates

Run the HR/payroll and HR workforce suites on PostgreSQL with FORCE RLS enabled,
using two organizations and multiple branches. Verify self-service cannot read another
employee, employee compensation is redacted for non-HR roles, employee activation
cannot be self-approved, leave and attendance decisions cannot be self-approved,
overlapping leave/attendance and interview bookings are rejected, and branch-scoped
users cannot cross branch boundaries. Complete recruitment-to-hire, all onboarding
tasks, contract signature, probation, leave accrual/approval, attendance approval,
unpaid-leave payroll effect, termination/offboarding and final payroll UAT with two
distinct users. Validate staging behavior against local employment-law requirements;
the platform records operational decisions but does not replace legal review.

Biometric clocks, turnstiles and external HRIS/time-clock products require a signed
vendor-specific connector and device/provider UAT; the attendance API is not proof
of biometric identity. Statutory rules remain organization-configured and must be
approved against current official KRA, NSSF and SHA evidence. The platform records
external payment/filed evidence but does not claim to submit statutory returns or
initiate bank transfers without a configured, certified provider.


## HR operational acceptance sequence

1. Create an employee in draft with a tenant-unique employee number, valid active department and branch, and an allowed reporting manager. Compensation fields are restricted to HR/payroll roles.
2. Submit the profile for independent approval and follow the permitted employment-state transitions. Recruitment hiring requires authenticated offer acceptance and creates a pending-onboarding employee.
3. Complete each required onboarding checklist item and have a different HR approver activate the employee. Self-service access is not enabled before activation.
4. Record contract evidence, probation, suspension, resignation, retirement or termination through the controlled lifecycle. Final offboarding requires the final working date, leave-balance review, returned/cleared assets, final documents, a final payroll run and confirmed net-pay settlement before linked organization membership is deactivated.
5. Employees submit leave through `/api/v1/hr/self-service/leave`; HR submits on behalf of employees through `/api/v1/hr/employees/{employee_id}/leave`. Both paths enforce employee/branch ownership, active employment, valid date ranges and overlap checks. Pending requests do not affect payroll. An independent HR approver accepts or rejects each request. Approved unpaid leave is prorated into the corresponding payroll calculation.
6. HR submits daily timezone-aware attendance with an idempotency key. The API derives worked/overtime minutes, rejects duplicate employee/day submissions and requires independent approval. Only approved attendance and explicit employee overtime policy are included in payroll.
7. Payroll preparation, submission, independent approval, GL posting, payment-batch approval and bank-statement confirmation are separate stages. Payslips are available as tenant/employee-scoped PDF downloads and employee self-service records.

## Explicit HR release boundaries

Employee onboarding/offboarding, attendance submission and approval, leave request/approval, payroll calculation and accounting/payment controls are implemented as API workflows. Leave entitlement accrual/balance calculation is not yet a configured policy engine in this release; offboarding requires HR to review and attest the employee leave balance externally. Do not represent leave balances as automatically accrued until the organization configures and accepts a leave policy implementation. Biometric clock identity, statutory filing and external payment initiation also require provider/device acceptance.

## Stage 18 — Workforce and Payroll Completion

This stage closes the remaining operational gaps in the canonical HR/payroll domain; it does not duplicate the existing employee, attendance, payroll, payslip, payment-batch or accounting implementation.

### Required implementation work

- **Leave entitlement ledger:** add tenant/branch-scoped, effective-dated leave policies and employee entitlement transactions. Accrual frequency, entitlement, carry-forward cap, expiry, negative-balance policy, proration and rounding must be organization-configured and versioned; no statutory entitlement is silently hardcoded. Approved leave must reserve/deduct the correct balance atomically. Reversal/cancellation must append compensating entries rather than edit history. Offboarding must calculate a traceable balance from this ledger, not rely solely on an HR attestation.
- **Payroll source reconciliation:** expose a read-only, tenant/branch-scoped reconciliation for payroll run totals versus immutable payslip totals, posted accrual journal, payment-batch items, settlement journals and statutory return snapshots. Any missing, duplicate, truncated or arithmetic-mismatched source must fail closed.
- **Statutory remittance evidence:** distinguish calculated schedules, approved filing packages, submitted returns, authority acknowledgements, assessed liabilities and confirmed payments. A typed receipt/reference must not be treated as provider confirmation. Provider callback signatures, idempotency, duplicate receipts and amount/currency matching require adapter-level verification before a filing/payment is marked accepted or settled.
- **Payslip delivery:** retain private per-employee PDF retrieval and delivery status; verify authenticated employee ownership, tenant/branch scope, no-store headers, encrypted outbox payloads, provider webhook authenticity, retries and bounce/complaint handling.
- **Operational acceptance:** test recruitment-to-hire, onboarding, employee self-service, attendance/leave approval, payroll calculation, independent approval, PDF retrieval, accrual posting/reversal, payment batch settlement and statutory reconciliation against PostgreSQL with FORCE RLS enabled.

### Stage 18 release blockers identified from the current implementation

1. Leave entitlement accrual and balance calculation are explicitly not implemented; final offboarding currently depends on an HR-reviewed leave balance attestation.
2. Statutory filing and payment workflows are operational records, not certified KRA/NSSF/SHA electronic submission or provider-confirmed payment integrations.
3. Bank/M-Pesa payroll transfer initiation is not implemented; the existing payment-batch flow records instructions and reconciles imported bank evidence.
4. Biometric/time-clock identity and vendor device acceptance are not implemented by the attendance API.
5. The existing payroll and workforce suites have not yet been demonstrated in this stage against a disposable PostgreSQL database with two-tenant/branch FORCE RLS, concurrency and browser-to-database acceptance evidence.

Do not mark Stage 18 accepted until the above blockers are either implemented and tested or explicitly accepted as external-provider dependencies with real sandbox evidence. Do not apply migrations to production or deploy this stage as part of this PR.


## Stage 18 — configured leave entitlement ledger

The API supports tenant- and branch-scoped leave policy configuration under `/api/v1/hr/leave/policies`. A policy is created as a draft, submitted by HR and approved by a different authorized user. Policies are effective-dated and explicitly configure annual entitlement, carry-forward cap, maximum balance, negative-balance behavior and proration basis; no leave entitlement rate is silently assumed.

- `POST /api/v1/hr/leave/accruals` posts period accruals for eligible employees under approved policies. The client supplies a bounded period and idempotency key. Employee and policy rows are locked during calculation; unique source and idempotency constraints prevent duplicate ledger entries.
- `POST /api/v1/hr/leave/requests/{request_id}/consume` converts an approved leave request into a negative ledger entry after checking the effective policy and available balance. Replays return the already-posted entry.
- `GET /api/v1/hr/leave/balances` reports balances from the append-only ledger.
- `POST /api/v1/hr/leave/ledger/{entry_id}/reverse` appends a compensating entry; it never edits or deletes the original transaction and requires a different authorized actor.
- Migration 0151 creates the policy and ledger tables with tenant RLS, FORCE RLS, restrictive branch scope and unique replay/source keys.

The leave entitlement ledger is an initial runtime increment, not full Stage 18 acceptance. Existing payroll calculation still requires end-to-end evidence that approved paid-leave consumption, unpaid leave and leave balances remain consistent across payroll snapshots and offboarding. PostgreSQL migration, RLS, concurrency, payroll reconciliation, statutory provider callbacks and payslip delivery webhooks remain release gates. Do not apply migration 0151 to production before disposable PostgreSQL and staging acceptance.

## Stage 18 verification hardening

### Leave → payroll → offboarding
- Paid leave approval now locks the employee and requires an effective approved leave policy. It posts the leave debit to the append-only ledger in the same transaction as approval; a requester cannot approve their own request.
- Payroll calculation rejects an approved paid-leave request without its corresponding ledger debit and records paid leave days plus per-type opening and closing ledger balances in the immutable calculation snapshot.
- Leave accrual balances are evaluated as of the accrual period end. Organization-wide policies are visible to authorized branch members as fallback, while branch-specific policies take precedence.
- Offboarding now calculates balances from the leave ledger through the final working date. A non-zero balance blocks completion; a checked boolean or free-text note cannot override the actual balance.
- Policy approval serializes on the organization row. Employee row locks and unique source/idempotency keys serialize leave accrual, approval and reversal operations.

### Payroll source reconciliation
- GET /api/v1/payroll/runs/{run_id}/source-reconciliation is a read-only check of run totals against immutable payslips, posted payroll accrual journal balance and branch lines, matched bank statement evidence, settlement journal and statutory filing receipts.
- A manually typed filing status or payment reference is not accepted as provider evidence. Manual transitions to statutory accepted/paid/reconciled and generic payment-instruction confirmed are blocked.

### Payslip delivery receipts
- The email worker stores Resend's provider message ID and records accepted separately from inbox delivery.
- POST /api/v1/webhooks/resend/payslips verifies the Resend/Svix signature using RESEND_WEBHOOK_SECRET, enforces a five-minute timestamp tolerance and bounded raw body, then records delivered, bounced, complained, delayed or failed outcomes against the provider message ID.
- delivered_at is written only after a verified email.delivered webhook. Replayed or out-of-order outcomes cannot regress terminal delivery state.
- Configure RESEND_WEBHOOK_SECRET in the existing OneCore API service and configure the Resend webhook destination to the route above. This configuration has not been applied or verified in staging.

### Provider and hardware acceptance boundary
- KRA has documented a GavaConnect / Enterprise API programme and has described the simplified PAYE API rollout as phased. Access for a specific taxpayer and the exact PAYE filing API contract must be confirmed with KRA before an adapter can submit live returns.
- NSSF employer instructions currently document the employer self-service SF24 conversion/upload, electronic payment order and receipt workflow. No public, generally available employer API contract has been verified in this implementation.
- SHA exposes an employer portal for employee registration, contributions and payments; no public employer API contract or webhook specification has been verified here.
- Therefore this branch does not pretend to submit KRA/NSSF/SHA returns or mark statutory liabilities paid. Those actions remain blocked pending authorized provider credentials, approved API specifications, sandbox access and real receipt callbacks.
- Bank payment confirmation remains based on exact imported bank-statement evidence and the generated settlement journal. Direct bank transfer initiation/confirmation requires the selected bank's corporate API contract, sandbox, credentials and callback/statement evidence.
- Biometric/time-clock attendance has not been accepted against physical devices. Device make/model, protocol or SDK, device identity provisioning, signed event format, clock synchronization, offline replay behavior and test hardware are required. Manual attendance is not described as biometric-verified.

### Test and release evidence
The new source-contract tests cover the new route contracts, signature verification, leave snapshot linkage, offboarding blocking and manual provider-status guards. They are not substitutes for running tests. Disposable PostgreSQL migration 0151/0152, tenant/branch RLS negative tests, concurrent payroll/leave posting, authenticated browser-to-API-to-database flows and staging provider/device acceptance remain required. Do not apply either migration to production or deploy this branch until those gates pass.
- `POST /api/v1/hr/leave/offboarding-settlements` clears a positive final leave balance only when a paid final payroll run contains an approved/applied earning adjustment explicitly labelled `Leave encashment: <leave_type>`, the bank-settlement evidence exists, and the reviewer is independent of the offboarding and payroll makers/approvers. It appends a ledger adjustment; it does not edit prior balances.

- Statutory remittance posting now requires an unmatched imported accounting bank-statement line: exact bank account, outgoing signed amount, transaction date, payment reference, statement period and branch must match. The line is locked and linked to the resulting statutory settlement journal. A typed reference alone cannot mark a batch remitted.

- Migration 0153 persists the exact statutory remittance bank statement line on the batch with a unique reference. The source-reconciliation endpoint now cross-checks that statement debit, matched journal line, posted remittance journal and provider filing receipt records.

- `POST /api/v1/hr/leave/rollovers` posts a year-end carry-forward expiry entry under the approved policy cap. It uses the policy's carry-forward limit, branch override precedence, employee locks and unique source/idempotency keys; original ledger entries are never edited. The rollover requires a separate HR administrator from the policy maker/approver.

## Stage 18 follow-up fixes

- Payroll snapshot creation now locks eligible employees, attendance rows and leave requests before reading payroll inputs. Leave approval, accrual and reversal operations lock the same employee row, preventing a payroll snapshot from racing with leave entitlement mutations.
- Approved paid leave must have its append-only ledger debit; the snapshot stores paid leave days, request IDs and opening/closing leave balances through the payroll period end.
- Offboarding stores the final ledger balance snapshot and blocks on any non-zero balance. Final payroll completion now requires the exact run-level payment item, matched bank statement reference/amount/currency/account, posted settlement journal, expected journal reference, branch consistency and tenant-owned bank/payable accounts.
- Payroll accrual reconciliation now checks each mapped expense/liability account against payslip-derived totals, not merely the aggregate debit/credit balance.
- Provider delivery acceptance is separate from actual delivery. Signed Resend events set delivered/bounced/complained/delayed/failed state; only the verified delivered event sets delivered_at.
- The generic statutory status endpoint cannot set accepted, rejected, paid or reconciled. The reconciliation route only treats provider receipts as verified when the provider signature-verification evidence and receipt timestamp are present. There is no fabricated KRA/NSSF/SHA API contract or synthetic receipt.

## External acceptance still required

KRA, NSSF and SHA submission/receipt callbacks remain unimplemented until the organisation's authorised provider contracts, endpoint specifications, credentials, sandbox and signed callback formats are available. Bank transfer initiation is not implemented: payroll payment instructions are not fund movement, and payment is only settled from exact imported bank statement evidence plus a posted settlement journal. Biometric attendance is not certified: the current attendance API remains supervisor-approved attendance, not proof of biometric identity. A named clock model/vendor, SDK/protocol, test device and normalized signed event contract are required for hardware acceptance.

PostgreSQL RLS, concurrency, migration upgrade/downgrade, full browser-to-database acceptance and provider/device UAT remain release gates. The source-contract tests added in Stage 18 do not replace a successful CI run or staging evidence.
### Kenya provider contract research (24 November 2026)

- KRA's GavaConnect public catalogue describes 16+ APIs, including PIN/TCC checkers and selected filing services. KRA's public PAYE notice says the simplified PAYE API rollout was initially integrated for selected government MDAs and would be exposed to other willing taxpayers gradually; this does not establish that this employer has PAYE API access. Do not infer PAYE filing capability from a GavaConnect developer account alone.
- NSSF's public employer self-service workflow documents payroll-file conversion to SF24, upload/submission, payment-order generation and receipt retrieval. This supports controlled export/import and human-confirmed receipt evidence, but is not a published general-purpose employer API contract.
- SHA's official employer portal supports employee registration, contribution submission and payment through the portal. No public employer API specification or callback contract has been verified for this project.
- Co-operative Bank publicly describes Co-op Connect API capabilities including Pesalink-to-phone/account, account-to-M-Pesa, internal funds transfer, balance enquiry, full/mini statements and instant transaction notifications; its corporate offerings also list salary/payroll processing and bulk payment channels. The exact API product, employer eligibility, payment initiation contract, authorization model, sandbox and callback specifications must be obtained directly from the bank before enabling a live payroll adapter.
- These official public descriptions are discovery evidence only. They do not prove that OneCore has been onboarded, authorized, credentialed, sandbox-tested or accepted by any provider.
- Concurrency lock order is now consistent: payroll run creation and leave-policy approval serialize on the organization row before dependent work; leave approval/consumption lock employee before request and policy; accrual locks employees in deterministic employee-number order. This avoids the previous employee/request/policy/organization lock inversion that could deadlock payroll and leave operations.
- API integration coverage now exercises a complete payroll run through approval, accrual journal, payment batch, imported/matched bank statement, settlement journal and read-only source reconciliation; it also exercises final offboarding after settlement. A signed webhook integration test persists delivery, delay, failure, bounce and complaint events. A PostgreSQL runtime-role test checks tenant and branch RLS for shared and branch-specific leave policies.
- These tests are committed but remain unverified until GitHub Actions allocates runners and reports completed job steps. No local test execution is available in this session.
Official provider references reviewed:
- KRA simplified PAYE rollout notice: https://www.kra.go.ke/news-center/public-notices/2230-kra-simplifies-the-paye-return-filing-process
- KRA GavaConnect API catalogue: https://developer.go.ke/apis
- NSSF employer self-service and SF24/payment-order resources: https://selfservice.nssf.or.ke/employers/
- NSSF employer guide: https://www.selfservice.nssf.or.ke/wp-content/uploads/download-manager-files/NSSF%20Employer%20Self%20Service%20Guide.pdf
- SHA employer portal: https://employers.sha.go.ke/registration/corporate
- Co-operative Bank corporate and Co-op Connect information: https://www.co-opbank.co.ke/corporate/corporates/

## Employee offer acceptance and guided onboarding — staged implementation

Migration `0160_hr_offer_and_employee_onboarding` adds versioned contract evidence and employee onboarding document metadata without replacing existing employee, offer, onboarding checklist or payroll tables.

### Versioned employment contract acceptance

- HR attaches a tenant-owned, malware-cleared confidential/restricted PDF to an outstanding offer using `POST /api/v1/hr/workforce/offers/{offer_id}/contract`.
- HR supplies the exact terms text and version shown to the applicant. The API records the file SHA-256 digest and refuses a contract from another organisation, a deleted file, a folder, an unscanned file or a non-PDF.
- Applicant self-service exposes the terms snapshot and an applicant-email-scoped five-minute private PDF download URL.
- Acceptance requires `terms_accepted=true`, the current terms version, the existing acceptance note and acceptance reference. The API rechecks the contract digest before recording acceptance and audits the accepted version and digest.
- Existing offer acceptance endpoints are retained. Offers without a versioned contract remain visible but cannot be accepted until HR attaches one.

### Employee self-service onboarding

- A pending employee is resolved only from the authenticated account email, active organisation membership, tenant scope and allowed branch scope. The client cannot submit an employee ID to select another person's profile.
- `GET /api/v1/hr/self-service/onboarding` returns the signed-in employee's pending onboarding state and their own document statuses.
- `PUT /api/v1/hr/self-service/onboarding` saves phone, date of birth, residential address and emergency-contact details into the existing employee onboarding record. The profile JSON is Fernet-encrypted at rest with a domain-separated key derived from the API secret; rotating that secret requires a planned decrypt/re-encrypt migration before rollout.
- `POST /api/v1/hr/self-service/onboarding/documents/{document_type}` accepts only National ID, KRA PIN, SHA and NSSF document types. The upload is limited to 10 MB and PDF/PNG/JPEG signatures are checked before malware scanning.
- Files are stored in existing private object storage under organisation/employee-scoped object keys, classified restricted, and linked through tenant/branch/employee-scoped document metadata. Uploads do not expose public URLs or add files to general employee-visible document listings.
- Replacing a document awaiting review supersedes the earlier pending upload. An already approved document cannot be replaced by the employee; HR intervention is required.
- Bank confirmation documents are not required. Bank details and payslip email preferences are handled in a later stage.

### Release and verification

The web self-service form includes personal details and the four statutory/identity uploads. The backend tests cover the new route registrations, tenant-scoped document model, profile validation and mandatory versioned acceptance. These are source changes only until CI and isolated PostgreSQL staging checks pass. HR document review, corrections, activation gates, bank details and payment-confirmed payslip email delivery remain separate later stages. Do not apply migration 0160 to production or deploy before all release checks pass.


## Employee onboarding completion: bank verification, document review and payment-confirmed payslips

The employee self-service onboarding flow remains part of the existing HR & Payroll solution.

- Bank details are submitted through `PUT /api/v1/hr/self-service/onboarding/bank-details`. The account number, account holder, bank, branch and bank contact email are encrypted with the existing HR onboarding profile encryption helper before storage in the tenant-owned onboarding record.
- The bank contact email is separate from the payslip email. Payslip email opt-in is explicit and the recipient must match the signed-in OneCore account email. No payslip email is sent to a bank contact address.
- HR bank verification is a maker-checker action through `POST /api/v1/hr/employees/{employee_id}/onboarding/bank-details/verify`. The submitter cannot verify their own details. The reviewer records a verification decision, note and evidence reference. This is an internal HR verification record, not a live bank-provider account-ownership API check.
- Restricted HR roles can inspect submitted bank details through `GET /api/v1/hr/employees/{employee_id}/onboarding/bank-details`; access is audited. Other roles receive 403.
- The HR review queue is `GET /api/v1/hr/employees/onboarding/documents?status=pending_review`. Private evidence downloads are issued for 120 seconds only after tenant, employee, branch, restricted classification and malware-clean checks. Review decisions are recorded through the document review endpoint; the uploader cannot approve their own evidence. Rejected evidence can be corrected by uploading a replacement; approved evidence cannot be replaced by the employee.
- Payroll readiness is reported by `GET /api/v1/hr/employees/{employee_id}/onboarding/readiness`. Activation is blocked unless the personal profile is submitted, all four statutory/identity documents are approved, bank details are independently verified and all required onboarding tasks are complete. Payroll-run preparation applies the same checks to employees who have an onboarding workflow record, so a later bank-detail change returns the employee to pending verification and blocks payroll until reverified. Legacy employees without an onboarding workflow retain their existing payroll path pending a controlled data migration.
- Payslip email is automatically queued only after the payroll payment instruction is reconciled to an exact bank statement reference, amount and currency and a posted settlement journal. The employee must have explicitly opted in. Manual send and retry endpoints apply the same bank-confirmation and opt-in gates. Existing encrypted outbox delivery receipts and retry tracking remain in use.
- No bank confirmation document is required. Bank verification is recorded by the authorized HR/payroll reviewer with an evidence reference.

## Acceptance coverage and release gates

The HR tests cover route registration, encrypted bank-detail payloads, independent document/bank review rules, tenant/branch scope guards, activation readiness gates and bank-confirmed payslip email policy. The full release acceptance must still run against a disposable PostgreSQL database with two organizations and at least two branches per organization. It must prove that organization A cannot enumerate, read, download, review, approve or verify organization B's employee data; branch-scoped users cannot cross branch boundaries; and email outbox rows are created only after matched payment evidence. CI and staging execution evidence is required before this change is considered production-ready.
