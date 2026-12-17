# OneCore Education — Release Acceptance Plan

**Status:** BLOCKED — not approved for production release  
**Date:** 2026-12-17  
**Scope:** School, College/TVET and University only  
**Release rule:** No production deployment, production database reset, or release-ready declaration until every mandatory gate below has reproducible passing evidence and an authorized sign-off.

## 1. Product boundary

OneCore Education is the first industry product. Its acceptance is independent of the public OneCore website redesign. Shared SaaS capabilities may be tested where they are required by Education, but Healthcare and SACCO implementation are explicitly excluded from this release.

The portal experience should follow an enterprise academic-administration pattern: role-specific administrator, lecturer/teacher, student and parent/guardian journeys; admissions and enrolment; student records; curriculum and course/class management; timetabling; assessment and grading; finance; communications; reporting; and integrations. AppKings publicly describes these areas in its Academic Administration System and academic-sector portfolio; this is a functional benchmark, not a request to reproduce its branding or proprietary implementation.

## 2. Acceptance journeys

### 2.1 School

1. Configure school identity, campuses/branches, academic years, terms, classes, streams, subjects, grading scales and fee structures.
2. Receive an admission application with supporting documents; review, approve/reject and enrol the learner.
3. Create or import learner, guardian and staff accounts; enforce guardian-to-learner authorization.
4. Assign class, stream, subjects and teachers; publish timetables.
5. Record daily attendance; support corrections with audit history and authorized approval.
6. Record continuous assessment and examinations; moderate, approve and publish results/report cards.
7. Raise fee charges, allocate receipts, reconcile bank and M-Pesa collections, calculate balances and arrears.
8. Request, approve, verify and post refunds using maker/checker separation and immutable provider evidence.
9. Deliver notices to the correct learner/guardian audience and expose delivery status.
10. Produce learner statements, class lists, performance reports and progression/transfer records.

### 2.2 College and TVET

1. Configure institution, campuses, departments, programmes, qualifications, levels, units/modules, academic periods and training calendars.
2. Process applications, entry requirements, document checks, selection, admission and registration.
3. Enrol learners into programmes, units and cohorts; manage prerequisites, credit/competency requirements and progression.
4. Support both scheduled academic assessments and competency-based practical assessment with assessor, rubric, evidence and moderation.
5. Record industrial attachment/work-based learning, supervisor assessment, logbooks and completion approval.
6. Manage fees, sponsorships, instalments, receipts, arrears, examination eligibility and clearance.
7. Verify qualification/award eligibility, independently approve awards, issue certificates/transcripts and allow learner verification.
8. Provide student, lecturer/instructor, registrar and finance portal views with strict role and institution scoping.

### 2.3 University

1. Configure faculties, schools, departments, programmes, academic years, semesters, courses, credit rules and fee structures.
2. Receive applications, validate entry requirements and documents, select, admit and enrol students.
3. Register students for courses; validate prerequisites, credit loads, capacity and timetable conflicts.
4. Manage lecturer assignments, attendance, continuous assessment, examinations, moderation, results and publication.
5. Run student service requests through department review, registry verification and completion.
6. Verify fees and outstanding balances before clearance; prevent premature graduation or award decisions.
7. Have Registry assess graduation eligibility; route award recommendations to an independent authorized approver.
8. Generate controlled transcripts/certificates, record issue history and let the student verify authenticity.
9. Preserve immutable audit evidence for all approval, grading, clearance, award and transcript events.

## 3. Five-institution synthetic acceptance matrix

Run the same end-to-end acceptance harness against five separately configured synthetic institutions:

| Tenant | Institution profile | Required coverage |
|---|---|---|
| EDU-01 | Primary/secondary school | Admissions, classes, attendance, assessment, report cards, fees, guardians |
| EDU-02 | Multi-campus school | Branch scoping, transfers, finance, refunds, notifications |
| EDU-03 | TVET college | Programmes, competency assessment, attachment, qualification and certification |
| EDU-04 | University A | Course registration, examinations, finance clearance, graduation and transcript |
| EDU-05 | University B | Same university lifecycle with independent data, roles, branding and domain settings |

Every tenant must have unique synthetic users, branches, programmes, learners, finance records and audit history. Run positive and negative cases, including:

- Premature approval, clearance, graduation or award must be rejected.
- Outstanding balances must block the relevant clearance/award transition.
- Requesters cannot approve their own requests; approvers cannot perform the independent verification/posting step.
- Unauthorized roles cannot read, create, approve, publish or issue records.
- Cross-tenant and cross-branch reads/writes, guessed IDs, nested resource IDs and file access must be denied.
- Transcript or certificate alteration, replayed issue requests and invalid verification references must be rejected.
- Duplicate payment/refund callbacks and reused provider receipts must be idempotently rejected or safely replayed without double posting.

## 4. PostgreSQL security acceptance

Run against a clean disposable PostgreSQL instance using the same runtime role/grants intended for deployment:

- Confirm the runtime role is NOLOGIN/NOSUPERUSER/NOCREATEROLE/NOBYPASSRLS and does not inherit privileged roles.
- Enumerate effective table, sequence, function and schema privileges; fail on unexpected write, DDL, ownership or bypass grants.
- Enumerate RLS-enabled and FORCE-RLS tables, policies, policy roles, command scopes and predicates.
- Verify every tenant-owned Education table has appropriate tenant and branch predicates.
- Execute five-tenant isolation probes using the real runtime role, not the migration owner.
- Test missing tenant context, wrong tenant, wrong branch, unauthorized object IDs and callback-token context.
- Verify service-role and migration-owner access is not accidentally exposed to application sessions.

No production database is to be cleared or mutated as part of these tests.

## 5. Backup and independent restoration

A backup is not accepted merely because a backup command or restore command exits successfully.

Required evidence:
1. Create a consistent encrypted backup of the disposable acceptance database and record timestamp, source identifier, schema version and object counts.
2. Verify the backup checksum independently before restore.
3. Restore into a separate empty PostgreSQL database with a separate connection and least-privilege restore procedure.
4. Confirm the restored Alembic revision is the expected single head.
5. Compare schema objects, row counts for critical Education and tenancy tables, key constraints, indexes, sequences and RLS policies.
6. Verify synthetic learner, assessment, invoice, payment, clearance, award and transcript records and their relationships.
7. Re-run tenant isolation and authorization probes against the restored database.
8. Record discrepancies and prove recovery-point/recovery-time objectives; a restore with failed assertions is FAILED.

## 6. Frontend acceptance

The canonical `apps/web` frontend must pass, on the release candidate commit:

- Frozen dependency installation and high-severity dependency audit.
- ESLint semantic rules; Prettier formatting check for changed source files.
- TypeScript no-emit check.
- Production build and route generation.
- Built public/private route smoke checks.
- Unit/component tests and browser tests for school, TVET and university role journeys.
- API contract tests against a live disposable backend.
- Existing platform login, roles, permissions, tenant switching, subscriptions, support and admin functionality regression checks.

A passing dependency install alone is not a passing frontend release.

## 7. Release evidence and approval

The release evidence bundle must contain:
- Exact Git commit and migration revision.
- CI run links and stage-by-stage outcomes.
- Five-institution E2E report with synthetic fixture IDs and negative-test outcomes.
- PostgreSQL role/grant/RLS report.
- Backup checksum and independent restore comparison report.
- Frontend build, lint, TypeScript, browser and API integration reports.
- Known limitations, rollback plan, operator runbook and monitoring/alert ownership.
- Separate approval from Education product owner, technical owner, security/data owner and production operator.

**Production approval:** NOT GRANTED.  
**Production deployment:** BLOCKED pending all mandatory gates and explicit authorization.

## 8. Current evidence ledger

| Gate | Status | Evidence / next action |
|---|---|---|
| Public redesign isolated from Education | VERIFIED | Separate draft PR #536; no merge or deployment |
| Frontend frozen-install mismatch | VERIFIED | Separate draft PR #537; frozen install, dependency audit and ESLint passed on run #50132756405 after aligning manifests and lockfile ranges. |
| Frontend TypeScript | FAILED | Same run reports 542 TypeScript diagnostics across production routes, API contracts and stale tests; build, route smoke and browser tests were skipped. This is a broader canonical frontend contract drift, not an install issue. |
| University student lifecycle test contract | IN PROGRESS | Separate P0 test-contract PR #534; re-run with current Education changes |
| School M-Pesa STK/refund callbacks | NOT VERIFIED | Draft PR #538; callback, independent settlement verification and ledger-posting tests pending |
| School/TVET/University complete journeys | NOT VERIFIED | Execute five-institution acceptance matrix |
| PostgreSQL role and migration gates | VERIFIED (CI) | Run #50133021889 passed least-privilege role provisioning, NOBYPASSRLS runtime-role setup, one Alembic head, full downgrade/re-upgrade and explicit append-only audit grant assertions. |
| Full backend regression suite | FAILED / RERUN PENDING | Previous completed pytest output snapshot reported 199 failures; three school M-Pesa source-contract failures were corrected in a subsequent commit. The later run was cancelled before a final test summary; logs also show RLS/permission failures in unrelated inventory, user and SACCO tables. Healthcare/SACCO implementation remains out of scope. |
| PostgreSQL roles/RLS/cross-tenant | NOT VERIFIED | Disposable five-tenant runtime-role test evidence required |
| Backup and independent restore assertions | FAILED / RERUN REQUIRED | A cancelled backend run restored the archive and verified its SHA-256, but the independent row-count assertion found memberships source=4 versus restored=2. The test run was cancelled while the database was still producing activity, so CI now skips restore comparisons on cancelled runs; a clean, completed run must determine whether this is a snapshot race or a genuine backup omission. |
| Frontend lint | VERIFIED (CI) | ESLint passed on PR #537 run #50132756405; Prettier remains a separate changed-file check. |
| Frontend typecheck/build/browser | FAILED / NOT RUN | TypeScript reported 542 diagnostics; build, smoke and browser steps were skipped. Must be reconciled and rerun on the final Education candidate. |
| Release runbook and production sign-off | BLOCKED | Produce evidence bundle; obtain explicit authorized approvals |

