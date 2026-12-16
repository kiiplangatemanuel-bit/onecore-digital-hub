# OneCore University ERP — Product and Engineering Gap Register

**Repository:** `kiiplangatemanuel-bit/onecore-digital-hub`  
**Assessment baseline:** `main` branch repository structure inspected 2026-12-16  
**Implementation branch:** `fix/education-lifecycle-schema-0171`  
**Release policy:** Frontend Vercel deployments remain paused throughout development. Render backend auto-deployment remains a separate process. Do not merge or deploy the frontend as part of this register.

## 1. Purpose and status definitions

This register maps the OneCore University ERP target scope against identifiable repository code. It is an engineering gap assessment, not a certification that every existing endpoint, screen, permission or test passes.

- **Existing:** a university-specific model/API or test file was identified.
- **Partial:** a related foundation exists, but important lifecycle, data, authorization, UI or acceptance coverage is not established.
- **Missing:** no university-specific implementation was identified in the inspected paths.
- **Verify:** code exists, but its runtime behaviour, frontend integration, permission matrix or tests must be demonstrated before release.

A generic resource entry in `apps/web/src/routes/app.$module.tsx` is a resource workspace, not proof of a complete, task-oriented university portal.

## 2. Existing university foundations

| Capability | Repository evidence | Assessment |
|---|---|---|
| Departments, programmes, admissions, applicant documents, enrolment and student profiles | `apps/api/app/api/education_management.py`; `apps/api/app/core/education_models.py` | Existing |
| Academic years, semesters, units, curricula, prerequisites, lecturer assignments, registrations, attendance and progression | `education_academics.py`; `education_academic_models.py` | Existing |
| Exams, exam registration, assessments, marks, moderation, approval and publication | `education_examinations.py`; `education_exam_models.py` | Existing |
| Fee structures, student billing, payments, receipts, M-Pesa STK and finance reports | `education_finance.py`; `education_finance_models.py` | Existing |
| Service requests, departmental clearance, registry completion, finance clearance, graduation, independent award approval and transcript verification | `education_student_lifecycle.py`; `education_student_lifecycle_models.py` | Existing |
| Education-focused tests | `apps/api/tests/test_education_management.py`, `test_education_academics.py`, `test_education_examinations.py`, `test_education_finance.py`, `test_education_student_lifecycle.py` | Existing test suites; execution status must be recorded by CI |
| General accounting, HR/payroll, inventory and procurement foundations | `finance_ops_models.py`, `hr_workforce_models.py`, `hr_payroll_models.py`, `inventory_models.py`, `procurement_workflow_models.py` and corresponding API modules | Reusable foundations; university workflows need integration and acceptance testing |
| Frontend | `apps/web/src/routes/app.$module.tsx`; HR route `app.hr-workforce.tsx`; general workspace shell/sidebar | Generic workspace exists; dedicated university screen coverage is incomplete or unverified |

### Existing education API surface identified

- Education management: `/education/departments`, `/education/programmes`, `/education/admissions`, admission document review, enrolment and student profile endpoints.
- Academics: `/education/academic-years`, `/education/semesters`, `/education/units`, `/education/curricula`, lecturer assignments, course registrations, attendance sessions/records and progression.
- Examinations: `/education/examinations`, registrations, assessments, marks, moderation, assessment approval, result publication and published results.
- Finance: `/education/finance/fee-structures`, billing, invoices, payments, M-Pesa STK, payment verification/posting, statements, receipts and reports.
- Student lifecycle: service requests, clearances, registry completion, finance clearance, graduation eligibility/applications, award approval, transcript issue and public verification.

Exact route prefixes are subject to the router mounting configuration; confirm the OpenAPI document before client integration.

## 3. Module-by-module gap register

| Module / capability | Existing code and reusable foundation | Missing APIs / data models to assess or build | Screens / portals required | Roles and permission boundary | Acceptance tests |
|---|---|---|---|---|---|
| University tenant setup and configuration | OneCore organization, branch, domain, branding, module activation and permissions infrastructure | University profile, campuses, faculties/schools, academic governance configuration, numbering schemes, grading scales and policy versions. Add university-specific configuration entities if not represented by organization/branch settings. | University setup wizard; campus/faculty configuration; academic policy settings; branding/domain setup | Tenant owner, university admin, registrar; platform support read-only with audited support access | Provision two synthetic universities; confirm independent domains, branding, configuration, numbering, data and users; reject cross-tenant reads/writes |
| Admissions and applicant management | `education_management.py`; `EducationApplicant`, `EducationApplicantDocument`, programme and department models | Partial: admission cycles, configurable application forms, applicant communications, offer acceptance, waitlists, deferment, credit transfer and admission analytics need explicit verification | Applicant self-service; admissions officer queue; reviewer workspace; offer/acceptance screen | Applicant limited to own application; admissions officer; document reviewer; admissions manager approves; registrar enrols | Submit application; enforce required evidence; reject incomplete/duplicate applications; verify independent decision; prevent enrolment before approved offer; tenant isolation |
| Student information system | `EducationStudent`, student profile and account-linking APIs | Student contacts/next-of-kin, sponsor, cohort, status history, holds, identity documents, emergency contacts, student-card lifecycle and profile change history | Student 360 profile; student self-service; registrar records; bulk import and validation | Student own record; authorized faculty/registry staff; sensitive identity fields restricted and audited | Import valid/invalid rows; detect duplicates; restrict fields; verify profile audit history and cross-tenant isolation |
| Academic structure and curriculum | `education_academics.py`; academic year, semester, unit, curriculum, curriculum-unit, prerequisite and lecturer assignment models | Curriculum versioning, accreditation mapping, programme structures, credit/contact hours, elective baskets, curriculum approval and effective dates | Faculty/programme setup; curriculum builder; unit catalogue; curriculum approval | Department chair proposes; dean/faculty reviewer; Senate/academic authority approves; registrar publishes | Validate prerequisites, credit totals, active curriculum version and historical student cohort mapping; prevent unauthorized edits after approval |
| Course registration and progression | Course registration, attendance and progression models/APIs | Add robust add/drop deadlines, overload/underload approvals, retakes, exemptions, credit transfers, deferment, inter-campus registration and progression rules by programme | Student course registration; advisor approval; department workload; progression review | Student submits own request; advisor/department approves exceptions; registrar administers rules | Reject prerequisite failure, timetable collision, credit cap breach and closed registration; test add/drop cut-off and progression decisions |
| Timetabling and room scheduling | Academic years, semesters, units, lecturer assignments and generic resources | **New:** `EducationVenue`, `EducationVenueResource`, `EducationTimetable`, `EducationTimetableSession`, `EducationTimetableConstraint`, `EducationTimetablePublication` | Timetable builder; room/lab calendar; lecturer calendar; student timetable; clash resolution; published timetable | Timetabling officer drafts; department chair reviews; registrar publishes; lecturer/student read scoped schedules | Prevent lecturer, room, cohort and student clashes; enforce room capacity and availability; handle reschedule audit; ensure unpublished schedules are not visible to students |
| Attendance | `EducationAttendanceSession`, `EducationAttendanceRecord` and session/record APIs | Partial: attendance policy, biometric/QR integration boundary, absence reasons, excused absence approvals, correction workflow and attendance analytics | Lecturer roll-call; student attendance history; department monitoring | Assigned lecturer marks; student views own; authorized HOD approves corrections | Only assigned lecturer can mark; duplicate marks prevented; edits audited; student cannot alter attendance; test offline/retry idempotency if supported |
| Examinations and assessment | `education_examinations.py`; `EducationExam`, `EducationExamRegistration`, `EducationAssessment`, `EducationAssessmentMark`, `EducationPublishedResult` | Partial: exam venue/seating, invigilation, scripts, deferred/supplementary exams, special arrangements, anonymous marking, appeals, result amendments and complete board-of-examiners workflow | Exam setup; candidate list; invigilator workspace; mark entry; moderation; results board; student results | Lecturer marks assigned units; moderator independently reviews; exam officer administers; board/authorized approver approves; registrar publishes | Block unregistered/ineligible candidate; lock closed marks; require moderation; prevent self-approval; no publication before approval; amendment requires reason and audit |
| Fees and student finance | `education_finance.py`; fee structures, fee lines and payment models; accounting invoice/payment infrastructure; M-Pesa integration | Partial: sponsorship/scholarship/bursary allocation, HELB funding ledger, payment plans, refunds, waivers, penalties, write-offs, instalments and multi-sponsor allocation need university-specific models/workflows | Fee setup; student statement; sponsor ledger; payment/reconciliation queue; refunds/waivers; finance dashboard | Bursar creates; independent approver authorizes; cashier records; reconciler verifies; student views own balances | Reconcile M-Pesa and bank evidence; idempotent callbacks; no duplicate receipts; maker-checker; balance and outstanding debt correctly block clearance; refund and reversal audit |
| Institutional accounting and budgets | General ledger, accounts, journals, budgets, financial statements and accounting reports in generic accounting workspace | Partial: university fund accounting, restricted grants, faculty/project cost centres, vote book, budget commitments, research fund accounting and fee-to-GL reconciliation | Bursar dashboard; budget holder workspace; GL; cost centre; grant/fund reports | Finance officer prepares; budget holder approves; controller posts; auditor read-only | Balanced journals; budget overspend rules; fund restrictions; student fee subledger reconciles to GL; period close and reversal tests |
| Graduation, clearance and transcripts | Full student lifecycle API/model family described above | Partial: award classification rules, Senate minutes/resolution evidence, certificate generation, certificate register, revocation/reissue, transcript amendment workflow, alumni identity and student transcript acknowledgement need verification | Student clearance tracker; departmental clearance queue; registry graduation board; award approval; transcript viewer/verification; certificate register | Department head, registry, finance, graduation/award committee, independent award approver, student, public verifier with minimal disclosure | Execute full sequence; reject premature approvals; outstanding balances block clearance; unauthorized roles blocked; cross-tenant denial; transcript digest tampering detected; revoked serial fails verification |
| Library and digital resources | No university-specific library API/model/screen identified in inspected paths | **New:** `LibraryBranch`, `LibraryItem`, `LibraryCopy`, `LibraryLoan`, `LibraryHold`, `LibraryFine`, `LibraryMember`, `LibrarySupplier`, `DigitalResourceLicense`, `LibraryAcquisition`; API for catalogue, circulation, reservations, fines, acquisitions, inventory, e-resource access and clearance status | Public catalogue; librarian workspace; circulation desk; student loans/fines; e-library; library clearance | Librarian/cataloguer; acquisitions officer; student/staff member; finance cashier; library manager | Loan eligibility; copy availability; due-date/renewal; reservation queue; fine calculation; lost/damaged item; clearance integration; tenant isolation |
| Research, grants and postgraduate supervision | Generic documents, workflows, finance and file management may be reused; no dedicated research domain identified | **New:** `ResearchProject`, `ResearchProposal`, `ResearchEthicsReview`, `ResearchGrant`, `GrantBudget`, `ResearchMilestone`, `ResearchPublication`, `ResearchDataset`, `PostgraduateSupervision`, `SupervisionMeeting`, `ThesisSubmission`, `ThesisExamination` | Researcher portal; ethics committee queue; grant manager; supervisor workspace; postgraduate student workspace; publications repository | Principal investigator; supervisor; ethics reviewer/committee; graduate school; grants officer; independent approver | No research starts before required ethics approval; conflicts of interest declared; grant spend within approved budget; supervisor access limited to assigned candidates; thesis examination approvals audited |
| Accommodation and student welfare | Student and finance foundations reusable; no dedicated hostel API/model/screen identified | **New:** `Residence`, `ResidenceRoom`, `ResidenceBed`, `AccommodationApplication`, `RoomAllocation`, `ResidenceInspection`, `WelfareCase`, `DisciplinaryCase`, `CounsellingReferral` with highly restricted case data | Accommodation application; allocation/room plan; residence manager; maintenance requests; welfare case intake; student status | Accommodation officer; warden; student own application; welfare specialist restricted to assigned cases; disciplinary panel | Prevent double allocation/over-capacity; payment/eligibility rules; room move audit; restrict counselling/disciplinary records; close welfare cases with controlled access |
| Learning management system | Existing identity, files, courses/units, assignments and generic workflows may be reusable; no dedicated university LMS domain identified | **New:** `LearningCourseSpace`, `LearningContent`, `LearningModule`, `LearningEnrollment`, `LearningAssignment`, `LearningSubmission`, `LearningQuiz`, `LearningAttempt`, `LearningGrade`, `LearningDiscussion`, `LearningEvent`; LTI/SCORM interoperability as required | Lecturer course workspace; student learning dashboard; content viewer; assignment submission; quiz; gradebook; discussion | Lecturer only assigned courses; enrolled student; LMS admin; moderator; academic records office read approved grades | Enrollment sync; due dates; late submission; plagiarism/integrity integration boundary; quiz attempt controls; grade release consent; LMS grade transfer requires validation and audit |
| Human resources and staff lifecycle | `hr_workforce.py`, `hr_workforce_models.py`; recruitment, employee, contract and offboarding foundations; HR tests | Partial: university-specific academic ranks, faculty appointments, tenure, sabbatical, promotion, workload, credential/qualification verification and adjunct/visiting lecturer contracts | HR staff file; recruitment; contract; promotion/tenure; workload; staff self-service | HR officer; line manager; dean; appointments/promotion committee; employee own record | Conflict-of-interest and maker-checker; contract dates; qualification evidence; restrict medical/disciplinary files; branch/tenant boundaries |
| Payroll and staff attendance | `hr_payroll.py`, `hr_payroll_models.py`; payroll runs, statutory rules, payment batches, attendance and payslips | Partial: academic workload/honoraria, part-time lecturer hourly payments, research grant payroll allocations, multiple appointments and university-specific payroll costing | Payroll run; staff payslip; lecturer workload; adjunct claims; statutory returns; finance posting | HR prepares employee data; payroll maker; independent payroll approver; finance verifier; employee own payslip | Maker-checker; statutory calculation regression; duplicate payment prevention; accounting reconciliation; confidentiality and employee self-service |
| Procurement and supplier management | `procurement_workflows.py`, `procurement_workflow_models.py`; suppliers, RFQs, requisitions, purchase orders, receipts, settlements, supplier portal and reconciliation | Partial: university procurement plans, tender committee, evaluation scoring, contract register, framework agreements, procurement thresholds, donor restrictions and public procurement reporting | Requisition; procurement plan; tender portal; evaluation committee; purchase order; goods receipt; contract register | Requester; budget holder; procurement officer; tender/evaluation committee; approver; independent verifier; supplier external portal | Threshold approvals; segregation of duties; tender confidentiality; conflict declarations; 3-way PO/receipt/invoice match; restricted fund budget control |
| Stores, inventory and assets | `inventory_completion.py`, `inventory_models.py`; warehouses, transfers, batches, stocktakes, valuation and replenishment; fixed asset accounting workspace | Partial: university stores issue/return, laboratory chemicals/equipment custody, IT asset assignment, asset tagging, maintenance, depreciation verification and disposal committee | Stores requisition; receiving; issue/return; asset register; custodian handover; maintenance; disposal | Storekeeper; department custodian; asset officer; finance; independent disposal approver | No negative stock; lot/expiry control where relevant; asset custodian history; depreciation/GL reconciliation; disposal approval and audit |
| Transport and fleet | No university-specific transport API/model/screen identified | **New:** `FleetVehicle`, `FleetDriver`, `FleetTrip`, `FleetBooking`, `FleetMaintenance`, `FleetFuelIssue`, `FleetIncident`, `FleetInspection` | Transport booking; dispatch board; vehicle/driver calendar; fuel log; maintenance; trip report | Transport officer; dispatcher; driver; requester; fleet manager approves exceptions | Prevent double booking; valid driver/vehicle; trip authorization; fuel variance alerts; maintenance/insurance expiry; tenant isolation |
| Campus healthcare | Generic healthcare modules exist (`healthcare_hospital.py`, `healthcare_privacy.py`) but are not evidence of a university clinic workflow | Partial/new: student clinic registration, appointment, encounter, consent, immunization, referrals, emergency contact, insurance billing and medical clearance. Reuse healthcare data models only after privacy review | Clinic reception; clinician workspace; student appointment; pharmacy/lab integration if authorized; aggregate de-identified health reports | Clinician; nurse; clinic receptionist with minimum necessary access; student own portal; health records custodian | Strict clinical confidentiality; consent; break-glass audited access; no medical details exposed to academic/disciplinary roles; secure retention and tenant isolation |
| Catering and campus retail | Generic POS, inventory, finance and procurement foundations | **New university workflows:** `CafeteriaOutlet`, `MealPlan`, `MealEntitlement`, `CateringOrder`, `CateringProductionBatch`, `CampusRetailAccount` if required | Cafeteria POS; meal-plan purchase; entitlement check; catering event orders; stock consumption | Cashier; catering manager; student; finance; stores | Prevent duplicate meal redemption; reconcile POS and inventory; meal plan balance; allergy data access restricted; refunds audited |
| Student and staff portals / communications | Generic workspace, identity, files, notifications and school resource configuration | Partial: university-specific navigation, dashboard aggregation, secure notices, academic calendar, personal timetable, requests, document downloads, accessibility and mobile workflows | Student portal; lecturer portal; dean/HOD portal; registry portal; finance portal; parent/sponsor portal only with explicit authorization | Role- and relationship-scoped access; student own data; lecturer assigned cohorts; sponsor only permitted financial view | End-to-end user journeys; deep-link authorization; stale session; notification privacy; mobile accessibility; no data leakage across users/tenants |
| Alumni and career services | Generic CRM/careers capabilities may be reusable; no dedicated university alumni domain identified | **New:** `AlumniProfile`, `AlumniConsent`, `AlumniEngagement`, `CareerOpportunity`, `GraduateEmploymentSurvey`, `AlumniGiving` | Alumni self-service; career office; employer portal; alumni directory with opt-in | Alumni own profile; career officer; employer restricted to published vacancies; advancement office | Consent-based directory; revoke consent; employer cannot browse student records; placement survey analytics de-identified |
| Governance, Senate, Council and compliance | Generic workflows, documents, audit and permissions | **New:** `GovernanceCommittee`, `GovernanceMeeting`, `AgendaItem`, `MeetingPaper`, `Resolution`, `ResolutionAction`, `ConflictDeclaration`, `AccreditationEvidence`, `PolicyVersion` | Senate/council secretariat; committee agenda; confidential papers; resolution tracker; accreditation evidence register | Secretariat; committee member; chair; registrar; council/Senate approver; internal auditor read-only | Meeting paper access only to invited members; quorum validation; conflict recusal; resolution approval; versioned evidence and immutable audit |
| Institutional analytics and statutory reporting | Generic reports and accounting/HR/education sources exist | **New:** governed metric definitions, data mart/snapshots, scheduled reports, cohort retention, completion, enrolment, staffing, research and finance dimensions; export/API registry for approved statutory returns | Vice-chancellor dashboard; dean dashboard; registrar analytics; finance analytics; regulator reporting | Executive sees institution-wide aggregate; dean scoped faculty; HOD scoped department; analyst uses approved de-identified data | Reconcile totals to source systems; enforce row-level scope; de-identify sensitive reports; export authorization; reproducible report snapshots |
| External integrations and interoperability | Integration registry, M-Pesa, email and general developer integrations | **New/adapt:** authorized connectors for KUCCPS, HELB, banks, identity, library systems, LMS LTI/SCORM, SMS and approved regulator reporting. Do not assume external API access exists. | Integration configuration; credential vault; sync status; reconciliation exceptions; mapping and retry queue | Integration administrator; finance verifier; registrar; platform operator with audited support | Mock provider contract tests; signature verification; replay/idempotency; retry/dead-letter; credential redaction; no live transaction without explicit enablement |
| Security, privacy and audit | Tenant membership, role permissions, branch scopes, audit patterns, healthcare privacy and platform controls | University permission catalogue, sensitive-field policy, data retention schedules, legal holds, consent register, privileged access reviews and formal threat model | Role/permission matrix; access review; audit explorer; data request/retention workflow | Tenant admin delegates roles; privacy officer; auditor read-only; platform support least privilege | Negative tests for unauthorized roles, branch scope, tenant boundary, IDOR, sensitive fields, exports, logs and privileged support access |

## 4. Required university role and permission catalogue

Use granular permissions rather than relying only on broad role names. The following is the target baseline; map it to OneCore's existing workspace role-permission engine and document any role aliases.

| Role | Allowed scope | Must not be allowed |
|---|---|---|
| University tenant owner | Tenant configuration, domain, module activation, delegated administration | Read clinical/counselling case contents by virtue of ownership alone |
| University administrator | Operational configuration and user administration within tenant | Approve own financial or academic decisions without independent authority |
| Admissions officer | Applicant records, application processing, document review assignment | Publish academic results or approve awards |
| Department chair / HOD | Department programmes, assigned staff, unit approvals, departmental clearance | Change finance clearance or independently issue transcripts |
| Dean / faculty officer | Faculty-level academic oversight and reports | Read unrelated faculty restricted cases |
| Lecturer | Assigned units, attendance, assessment marks and learning content | Edit unassigned classes or approve own marks as moderator |
| Examination officer | Exam logistics, candidate lists, assessment workflow | Alter marks after closure without authorized reopening and audit |
| Independent moderator | Assigned moderation and mark review | Be the original mark author for the same approval |
| Registrar | Student records, registry clearance, graduation administration and transcript workflow | Override unpaid balances or bypass independent award approval |
| Finance officer / bursar | Fee structures, billing, payments, statements and reconciliation | Verify own payment evidence or waive balances without approval |
| Finance approver / controller | Independent fee/waiver/refund and posting approvals | Approve transactions they originated |
| Library officer | Catalogue, loans, holds, fines and library clearance | Access student clinical or unrelated welfare records |
| Accommodation officer / warden | Applications, allocations and residence operations | Access counselling notes or unrelated financial details |
| HR officer | Staff records, contracts, leave and payroll preparation | Access student academic/medical records |
| Research ethics reviewer | Assigned research ethics submissions | Review own proposal or access unrelated HR/student case data |
| Clinician / health records custodian | Minimum necessary clinical record access | Disclose clinical data to academic, finance or discipline roles without lawful basis |
| Internal auditor | Read-only audit and approved reporting scope | Modify operational records |
| Student | Own profile, registration, timetable, results, balances, requests, clearance and issued documents | View another student's private records or alter official academic/finance data |
| Alumni | Own consented alumni profile and published career services | Access historical student records by default |
| Sponsor / guardian | Only explicitly authorized student information | Access full academic/clinical/welfare record by default |
| Public verifier | Minimal transcript/certificate verification response | Search student records or retrieve full transcript without authorization |

**Authorization requirements for every module:** tenant scope must be applied in database queries; branch/campus/department scope must be checked server-side; object ownership must be checked on every read and write; sensitive exports must be separately permissioned; every approval and override must be audited. Hiding a frontend button is not authorization.

## 5. Shared database and API design standards

1. Every university-owned record must carry an enforceable tenant/organization identifier. Where campus/branch scope applies, include a branch/campus identifier and enforce it in queries and writes.
2. Use foreign keys, unique constraints and indexes for tenant + business identifiers. Prevent duplicate admission numbers, student numbers, transcript serials, course registrations and payment references within their defined scopes.
3. Use explicit status transitions, not arbitrary status patches, for approvals, marks, fee payments, procurement, clearance, graduation and transcript issuance.
4. Persist actor, timestamp, reason, before/after audit evidence and correlation/idempotency key for financial, academic and identity-sensitive operations.
5. Use immutable or append-only history for published results, transcript snapshots, accounting journals, award decisions and sensitive case access.
6. Use optimistic/pessimistic locking for scarce allocations, room/venue booking, inventory and payment posting.
7. Use a transactional outbox or equivalent durable event mechanism for cross-module notifications and integrations. Do not rely on frontend orchestration for critical lifecycle rules.
8. Provide pagination, filters, export limits, consistent error contracts and OpenAPI documentation for every endpoint.
9. Avoid storing clinical, counselling, disciplinary and identity-document contents in general-purpose logs or analytics.
10. Model effective dates and version history for curricula, fee structures, grading scales, academic regulations and payroll rules.

## 6. End-to-end release acceptance suite

These are release gates, not merely unit-test suggestions. Run against synthetic records in a dedicated staging university tenant. No live student data or live payment transactions.

### A. Tenant provisioning and isolation
- Provision University A and University B with different branding, campuses, programmes, users and domains.
- Create equivalent student IDs in both tenants where identifier generation permits.
- Attempt cross-tenant GET, list filters, object ID substitution, update, delete, exports, file download and background job access.
- Expect denial or non-disclosure; verify no cross-tenant side effects.
- Verify tenant configuration, branding, documents and integrations do not leak.

### B. Admissions to enrolment
- Applicant submits valid and invalid applications.
- Reviewers verify documents; admissions officer recommends decision; authorized approver issues offer.
- Applicant accepts; registry enrols and links student account.
- Negative cases: missing evidence, duplicate applicant, unauthorized decision, enrolment before offer acceptance, changed programme after approval, cross-tenant document URL.

### C. Academics and registration
- Configure academic year, semester, programme, versioned curriculum, units and prerequisites.
- Assign lecturer; student registers within dates and credit limits.
- Attempt prerequisite failure, duplicate registration, closed registration, overload, unit not in curriculum and lecturer scope violation.
- Verify approved add/drop, retake, exemption and progression history.

### D. Timetabling
- Create rooms with capacity/resources and lecturer availability.
- Schedule cohorts and units; attempt room, lecturer, cohort and student conflicts.
- Verify no conflicting publication; test reschedule, cancellation, notifications and student timetable visibility.

### E. Attendance and examinations
- Lecturer marks attendance for assigned unit; student views own record.
- Create exam and candidate list; reject ineligible candidates.
- Enter marks; close marking; independent moderator reviews; authorized board approves; registrar publishes.
- Attempt mark changes after closure, self-moderation, unauthorized reopening and premature publication.
- Verify amendments retain prior values and reasons.

### F. Fees, payments and accounting
- Approve fee structure, bill student, record synthetic M-Pesa/bank payment evidence, verify and post payment.
- Replay provider callback and duplicate idempotency key; ensure no duplicate payment or receipt.
- Attempt self-verification, unauthorized waiver/refund, posting unverified payment and over-allocation.
- Reconcile student subledger with accounting control accounts and bank settlement.

### G. Graduation and transcript lifecycle
- Student submits service request.
- Department head reviews and approves.
- Registry verifies and completes clearance.
- Finance verifies fees and outstanding balances.
- Registry checks graduation eligibility.
- Independent award approval is completed.
- Transcript is issued and verified by the student.
- Negative tests: premature registry completion, outstanding balance, unauthorized users, cross-tenant access, missing academic requirements, reused award approval, transcript tampering, revoked serial and altered transcript snapshot.
- Verify that every stage is separately authorized, timestamped and auditable.

### H. Library, accommodation and LMS
- Library: catalogue, copy availability, loan, renewal, reservation queue, fine and library clearance.
- Accommodation: application, capacity, allocation, room change, cancellation, payment status and double-allocation prevention.
- LMS: enrolment sync, course content access, assignment submission, late policy, quiz attempt and approved grade transfer.
- Test that one student's records are not visible to another student or an unrelated lecturer.

### I. HR, payroll, procurement and campus operations
- HR: recruit, appoint, contract, leave, attendance, payroll and offboarding.
- Payroll: maker-checker, statutory calculation, payment batch, bank reconciliation and GL posting.
- Procurement: requisition, budget check, tender/RFQ, evaluation, PO, receipt, invoice match and settlement.
- Inventory/assets: custody, stock issue/return, transfer, stocktake, valuation and disposal.
- Transport/catering: booking conflict, driver/vehicle authorization, meal entitlement, POS reconciliation and refund.

### J. Privacy, security and operations
- Test every endpoint with unauthenticated, wrong-role, wrong-tenant, wrong-branch and object-ID substitution requests.
- Test sensitive field masking, audit trail, file access, exports, session expiry and privileged support.
- Test backup/restore, migration rollback, job retry, webhook replay, notification failure and observability.
- Verify no secrets, payment credentials, clinical notes or document contents appear in logs.

## 7. Required frontend screen inventory

The current generic module resource workspace can support internal operations during development, but the product should have task-oriented screens rather than a long list of raw API resources.

| Portal | Required screen groups |
|---|---|
| Applicant | Application wizard, document checklist, application status, offer and acceptance |
| Student | Home, profile, registration, timetable, attendance, LMS, results, fee statement/payments, service requests, clearance, graduation, transcript, library, accommodation, notices |
| Lecturer | Teaching dashboard, assigned units, class lists, timetable, attendance, assessments, marking, moderation responses, LMS |
| HOD / Dean | Department/faculty dashboard, curriculum, lecturer assignments, registration exceptions, progression, departmental clearance, results approval, workload |
| Admissions | Application queue, document verification, selection, offers, enrolment |
| Registry | Student records, academic calendar, registration, exam publication, service requests, clearance, graduation eligibility, award register, transcripts, certificates |
| Finance | Fee structures, billing, payments, reconciliation, waivers/refunds, sponsor accounts, reports, finance clearance |
| Library | Catalogue, acquisitions, circulation, reservations, fines, e-resources, clearance |
| Accommodation | Residence inventory, applications, allocation, room changes, welfare request routing |
| Research office | Proposals, ethics review, grants, budgets, supervision, thesis and publication register |
| HR | Recruitment, employee records, contracts, leave, attendance, workload, payroll, self-service |
| Procurement / stores | Procurement plan, requisitions, tendering, approvals, purchase orders, receipts, inventory and assets |
| Clinic | Reception, appointments, clinical records and restricted reports |
| Executive | University-wide KPI dashboard, faculty dashboards, finance, enrolment, completion, staffing and compliance |
| Auditor / privacy officer | Read-only audit, access review, retention and compliance evidence |

Each screen must have loading, empty, error, permission-denied and success states; accessible forms; server-side pagination; responsive mobile layout; and role-aware navigation. A hidden menu item is not a substitute for API authorization.

## 8. Delivery priorities and exit criteria

### P0 — Complete and harden the existing core
1. Admissions → enrolment → student profile.
2. Academic structure → curriculum → registration → attendance.
3. Exams → moderation → result approval → publication.
4. Fee structure → billing → payment verification → posting → reconciliation.
5. Service request → departmental clearance → registry completion → finance clearance → graduation eligibility → independent award approval → transcript.
6. Tenant, branch, object-level and role-based security.
7. Dedicated student, lecturer, registry, HOD and finance portal journeys.

**Exit:** all P0 end-to-end and negative tests pass on synthetic staging tenants; no unresolved critical/high authorization or financial integrity defects.

### P1 — Essential university operations
1. Timetabling and venue allocation.
2. Library and library clearance.
3. Accommodation and student welfare.
4. Institutional accounting, budgets and sponsor/HELB funding.
5. Research, postgraduate supervision and ethics review.
6. LMS and academic system integration.

**Exit:** workflows, data models, permissions, screens, audit and integration tests complete for each selected module.

### P2 — Extended campus ERP
1. HR academic appointments, workload and payroll enhancements.
2. Procurement, tenders, stores, fixed assets and laboratory equipment.
3. Transport and fleet.
4. Campus healthcare and catering.
5. Alumni and career services.
6. Governance, accreditation and institutional analytics.

**Exit:** module-level acceptance, integration/reconciliation and security tests pass; operational support and backup procedures documented.

### P3 — External integrations and scale
- KUCCPS/HELB and other authorized national integrations.
- Bank and payment-provider reconciliation.
- Library interoperability and LMS standards.
- Approved statutory reporting.
- Performance, disaster recovery and multi-campus scale tests.

**Exit:** provider sandbox contracts pass; production credentials and live transactions require separate approval.

## 9. Frontend deployment hold — mandatory

The user instruction is to keep Vercel frontend deployments paused until full development is complete.

- Keep the Vercel Git deployment pause configuration in place.
- Continue frontend development and commits on development branches.
- Do not trigger manual Vercel deployments during this phase.
- Do not merge a frontend release to production merely to preview unfinished screens.
- Backend Render auto-deployment remains separately managed; validate API compatibility with tests and staging.
- Run local/CI type checks, lint, unit tests, API tests and build checks without deploying the frontend.
- Before reopening, require P0 and agreed P1 acceptance gates, security review, migration/backup readiness and an explicit release approval.
- Only after approval should the Vercel deployment hold be lifted and one controlled release deployed and verified.

## 10. Engineering work item template

For every gap, create an issue with:
- Module and user journey.
- Current repository evidence and exact files.
- API contract (method, route, request/response, errors).
- Database entities, tenant keys, foreign keys, constraints and migration.
- Role/permission matrix and object-scope rules.
- Screens and portal roles.
- Audit and notification events.
- Unit, API, integration, tenant-isolation and negative acceptance tests.
- Migration/backfill and rollback plan.
- Observability and support runbook.
- Definition of done and reviewer sign-off.

**Definition of done:** database migration, API, authorization, audit, UI, tests, documentation and staging evidence are all complete. A route or screen existing alone does not close a gap.
