# OneCore Education — Release Acceptance Plan

**Status:** BLOCKED — not approved for production release
**Release candidate branch:** release/education-rc-2026-12-17 (created from main at 764eec8785ede5e6aa61ede09fce790b8bac4d9d)  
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
| EDU-01 | Junior school | Admissions, learners, classes, attendance, assessment, report cards and fees |
| EDU-02 | Senior school | Grades/streams, academic periods, admissions, attendance, assessment and results |
| EDU-03 | College | Departments, programmes, intakes, units, course registration, finance and student services |
| EDU-04 | TVET institution | Trades/programmes, intake periods, competency assessment, qualification and certification |
| EDU-05 | University | Faculties/departments, programmes, semesters, course registration, examinations, clearance, graduation and transcripts |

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
| Public website redesign isolation | IN PROGRESS | Kept on its separate redesign branch/PR #539; not copied into this Education release candidate. |
| Frontend dependency baseline | IN PROGRESS | Candidate includes workspace manifest/lockfile reconciliation and ESLint configuration from the isolated frontend repair work; clean candidate CI run pending. |
| Frontend route generation and metadata contracts | IN PROGRESS | Added TanStack Router Vite route generation before React, build-before-typecheck ordering, and typed pageHead; verify generated route tree and TypeScript in CI. |
| Frontend API contracts | IN PROGRESS | Restored MFA/session APIs and added typed public portal, support, download, organization-context contracts; corresponding API tests need a clean run. |
| Frontend lint/typecheck/build/browser | NOT VERIFIED | Previous repair branch had 542 diagnostics before route generation and API contract reconciliation. No candidate-stage passing evidence yet. |
| University student lifecycle and transcript migration | IN PROGRESS | Candidate adds migration 0180_transcript_composite_index after current main head 0179_product_client_provisioning; migration graph and rollback must pass. |
| School M-Pesa STK/refund callbacks | IN PROGRESS | School-specific STK and B2C refund routes/callback handling integrated into current main M-Pesa router; settlement reconciliation, independent verification and ledger-posting tests pending. |
| Five-institution provisioning/isolation | IN PROGRESS | PostgreSQL acceptance test now provisions junior school, senior school, college, TVET and university, checks per-tenant academic structures and API/RLS boundaries; clean CI run pending. |
| PostgreSQL role and RLS gates | IN PROGRESS | Backend CI now asserts NOLOGIN/NOSUPERUSER/NOCREATEROLE/NOBYPASSRLS/NOINHERIT, append-only audit grants, FORCE RLS and policies for organization-scoped tables. Run pending. |
| Full backend regression suite | NOT VERIFIED | Must run to completion on this candidate; classify and fix all Education/shared-platform failures without starting Healthcare/SACCO implementation. |
| Backup and independent restore assertions | IN PROGRESS | Backend CI compares Alembic revision, public table inventory and row counts, RLS flags/policies, constraints, indexes and sequence state after an isolated restore. Previous cancelled-run mismatch (memberships 4 vs 2) remains unresolved until a clean completed run. |
| Five-institution end-to-end workflow matrix | NOT VERIFIED | Provisioning and isolation coverage added; school admissions/fees, college course registration, TVET competency assessment, university clearance/graduation/transcripts and role-specific portal flows must all pass. |
| Release runbook and production sign-off | BLOCKED | Produce commit-pinned evidence bundle, rollback/runbook, monitoring ownership and authorized product/technical/security/operations approvals. |
 Release runbook and production sign-off | BLOCKED | Produce evidence bundle; obtain explicit authorized approvals |

