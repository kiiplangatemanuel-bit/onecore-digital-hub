# OneCore Education Management — Verified Capability Gap Report

**Repository:** `kiiplangatemanuel-bit/onecore-digital-hub`  
**Audit baseline:** `main` at `fb643bcdb7ca1390a28d6673102ebe01aa141430`  
**Audit date:** 15 December 2026  
**Scope:** University/college Education Management, compared with the repository's current implementation.  
**Status:** Source inspection completed; runtime test suite and staging database were not executed during this repository-only audit.

## Executive finding

OneCore already has a meaningful **School Management** implementation. It is not, however, a complete university Student Information System. Its canonical entities are school classes, learners, subjects, assessments and daily attendance. The advanced school API adds admissions, examination timetables, moderation, fees, payment allocation, statements, teacher/staff and guardian portals, report cards, transcripts and reconciliation.

The university implementation must therefore be built as a higher-education domain within the existing OneCore Education Management solution. It must not repurpose K–12 class/learner records as university programme/semester/course records, and must not create new authentication, finance, workflow, document or audit engines.

## Evidence inspected

- `apps/api/docs/SCHOOL.md` — explicitly describes the school foundation as incomplete and lists delivered scope, limitations and advanced increments.
- `apps/api/app/api/routes.py` — school class, learner, admission, enrolment, subject, assessment, mark, grading, publication and attendance routes.
- `apps/api/app/api/school_advanced.py` — advanced admissions, evidence review, safeguarding, exam timetable/seating, moderation, fees, payment verification/allocation/posting, statements, guardian/teacher/staff portals, report cards, transcripts, notifications and reconciliation.
- `apps/api/app/core/models.py` — relational `SchoolClass`, `SchoolLearner`, `SchoolSubject`, `SchoolAssessment`, `SchoolMark`, `SchoolGradeBand`, `SchoolEnrollmentHistory` and `SchoolAttendance` models; shared `Organization`, `Membership`, `Record` and `AuditEvent`.
- `apps/api/app/core/module_registry.py` and `apps/api/app/core/authorization.py` — existing tenant module key `school`, role grants and permission/module routing.
- `apps/api/app/api/workflow_engine.py`, `apps/api/app/api/document_center.py`, finance/accounting routes and M-Pesa integrations — existing shared services to reuse.
- `apps/api/migrations/versions/0007_school.py`, `0013_school_attendance.py`, `0019_school_learner_placements.py`, `0151_school_fee_mpesa_intents.py` — existing school and payment integration migrations.
- `apps/api/tests/test_school.py` and `apps/api/tests/test_school_postgres_acceptance.py` — school schema, route, role and PostgreSQL acceptance test coverage.
- `src/routes/app.$module.tsx` and `src/components/workspace/WorkspaceSidebar.tsx` — existing generic school workspace; no dedicated university portal route family was found.
- `apps/api/app/main.py` and `apps/api/migrations/env.py` — router and model registration conventions.

## Verified capability matrix

| Requested capability | Existing implementation evidence | University gap | Status |
|---|---|---|---|
| Admissions | School applicant creation; advanced application review, private evidence references, independent evidence/safeguarding review, decisions, waitlist and enrolment | Application is class-targeted and contains school/safeguarding assumptions; no university programme/intake admissions lifecycle | Partial |
| Student Information Management | `SchoolLearner` records, admission numbers, guardian fields, status and class placement history | No university student record, programme ownership, student number lifecycle, linked student account or university profile | Missing for higher education |
| Departments and programmes | Organisation branches and generic records exist | No typed education department, faculty/school or programme catalogue | Missing |
| Academic calendar | School academic-year and term fields | No typed university academic year/semester calendar and registration windows | Missing |
| Units and course registration | School subjects and class/subject assessments | No course/unit catalogue, prerequisites, credit hours, programme structure or semester course enrolment | Missing |
| Attendance | Daily attendance by class/date with tenant/branch checks and uniqueness | No university course/session attendance or lecturer assignment scope | Partial |
| Examination Management | Assessments, marks, grade bands, moderation, timetable sessions and seating plans | No university exam candidate registration, exam eligibility, supplementary/special exam lifecycle or transcript policy engine | Partial |
| Finance Management | School fee charges, payment records, allocation, verification, posting, statements, refunds/assistance and reconciliation; school fee M-Pesa intent linkage; shared accounting journals | No typed university fee structure, programme/semester billing rules or dedicated university finance workspace; existing charge records require validation against current finance contracts | Partial |
| Student Services | Shared workflow, support and notification infrastructure | No student request catalogue, case ownership, evaluations or student complaints linked to student records | Missing |
| Clearance Management | No school/university clearance domain was found | No departmental obligations, clearance cases, graduation clearance or approval chain | Missing |
| Lecturer Workspace | Teacher portal and staff portal with school class assignments; school roles are narrow | No university lecturer assignment to programmes/units/semesters, course class lists or lecturer workspace | Partial |
| Registrar Workspace | Admissions and academic records endpoints exist | No dedicated registrar dashboard or university-specific approvals and controls | Missing |
| Finance Workspace | Shared Finance & Accounting and school fee endpoints exist | No university fee officer role/workspace, programme fee configuration and student-account operational view | Partial |
| University Superadmin | Existing organisation admin, permission, workflow, reporting and audit services | No education-specific institutional configuration and oversight workspace | Partial |
| Student Portal | Guardian portal with explicit learner links and permissions | Guardian portal is not a student portal; no self-owned university dashboard or student account APIs/UI | Missing |

## Existing reusable platform services

1. **Identity:** existing OneCore users, memberships, sessions and authentication. Student accounts must be OneCore identities, not a second login store.
2. **Organisation and branches:** tenant ownership and branch scoping already exist.
3. **Permissions:** central membership role/action checks and module access exist; university roles need explicit grants.
4. **Finance:** use existing accounting journal, invoice, payment, reconciliation and M-Pesa infrastructure. Do not create a parallel general ledger.
5. **Workflow:** use existing approval/task/workflow engine for admission decisions, marks approval, requests and clearance.
6. **Documents:** use existing managed-file/document centre, classification, versioning and private storage.
7. **Notifications:** use existing notification/outbox services and configured delivery adapters.
8. **Audit:** use existing audit events for sensitive academic, identity and financial actions.
9. **Reporting:** use existing reports/analytics and tenant-aware query conventions.

The current module registry exposes the stable tenant module key `school`, and the BOS catalogue maps Education Management to that capability. Preserve the key to avoid breaking entitlements while updating its presentation and university functionality.

## Priority implementation plan

### Phase 0 — Repository audit
- Completed by source inspection and this report.
- Runtime tests, PostgreSQL migration execution, staging smoke tests and security review remain unverified.

### Phase 1 — University Student Information Management
- Add typed university departments and programmes.
- Add university admissions applications, review decisions and enrolment.
- Add authoritative university student profiles and OneCore identity linkage.
- Preserve the existing K–12 `SchoolLearner` model and API unchanged.
- Tenant/branch RLS, audit, validation and automated tests are mandatory.

### Phase 2 — Academic Management
- Academic years, semesters, registration windows.
- Unit catalogue, programme structures, prerequisites and credit rules.
- Course registration, lecturer assignments, class lists, attendance and progression.

### Phase 3 — Finance Management
- Approved programme/intake/semester fee structures.
- Student billing through shared Finance & Accounting.
- Payment intents, provider verification, allocation, statements, reconciliation and refunds.

### Phase 4 — Examination Management
- Exam eligibility/registration, assessments, marks, moderation, grading, approval/publication, supplementary/special exams and transcripts.

### Phase 5 — Student Services and Clearance
- Student requests, evaluations, complaints, communications, departmental clearance and graduation clearance.

### Phase 6 — Staff and Lecturer Workspace
- University teaching assignments, course rosters, attendance, assessment/marks entry and approvals.

### Phase 7 — Registrar and University Administration
- Registrar operational workspace, education configuration, permissions, reporting, audit and monitoring.

### Phase 8 — Student Portal and end-to-end acceptance
- Student-owned mobile-friendly dashboard and self-service.
- Complete admissions-to-graduation acceptance across all five workspaces.

## Phase 1 data and security design

Phase 1 introduces only the missing higher-education master/identity records: departments, programmes, applicants and students. These are organisation-owned records with optional branch scope. Student login remains an existing OneCore `User` linked through a OneCore `Membership`; no password or separate identity fields are added to the education schema. Student account linkage must verify the same organisation membership and matching account email.

Every new table must have organisation RLS and branch-scope RLS in PostgreSQL. Every endpoint must also enforce active membership, role permissions, branch access, resource ownership, validation, transaction boundaries and audit events.

## Verification limitations and release gates

- This audit read repository source and tests but did not execute the test suite or connect to the configured database.
- Existing school documentation itself states that the school foundation is not a complete SIS and requires CI, migration, security and pilot verification.
- No production database changes, deployment or migration execution are authorised by this report.
- Each phase must pass backend tests, frontend checks, migration upgrade/downgrade checks, tenant-isolation tests and staging end-to-end acceptance before promotion.
- The unrelated open website/portal pull request #517 remains separate from this Education implementation branch.

## Acceptance definition

A phase is complete only when its API, persistence, permissions, audit, frontend and automated tests work together against real OneCore services. A route, generic JSON record form or dashboard mock alone does not satisfy acceptance.


## Phase 1 implementation record — feature branch

The Phase 1 implementation increment is staged on `feat/education-management-university-foundation` and tracked in draft PR #518.

Implemented in this increment:
- Higher-education relational models: `EducationDepartment`, `EducationProgramme`, `EducationApplicant` and `EducationStudent`.
- Migration `0165_education_student_information` (following the corporate-management merge head), with organisation RLS, restrictive branch-scope RLS, unique constraints, status checks and reversible downgrade.
- Department and programme listing/creation, programme updates, admissions submission, independent decision, approved-applicant enrolment, student listing/profile retrieval, profile updates and existing OneCore account linking.
- New `student`, `lecturer`, `registrar`, `education_finance`, `education_finance_approver` and `university_admin` role grants using the existing `school` module entitlement.
- University admissions and student-record controls in the existing canonical Education Management workspace.
- Automated schema, route registration, role/entitlement and migration contract tests.

Security and data integrity choices:
- Higher-education student records are separate from K–12 `SchoolLearner` records.
- A student login is linked to an existing OneCore `User` and active `Membership`; no separate password or identity store is created.
- Account linking requires an existing student-role membership in the same organisation and an exact email match.
- Admission creators cannot decide their own applications.
- Student record reads are limited to students viewing their own linked record or authorised institutional staff; lecturers do not receive unrestricted registry access.
- Generic student profile updates cannot set `completed` or `graduated`; those statuses are reserved for future progression and clearance workflows.

Not yet implemented in Phase 1:
- Admission document upload and independent evidence review for university applicants.
- Student account invitation/provisioning flow; linking currently requires the OneCore student membership to exist first.
- Self-service application submission and the full student portal.
- University academic calendar, semester, units, course registration and progression.

**Validation state:** GitHub Actions are being used to validate the branch, including PostgreSQL migration upgrade/downgrade, backend tests, tenant isolation, frontend lint/type-check/build and frontend tests. The phase must remain unmerged and undeployed until all checks and staging acceptance pass.
