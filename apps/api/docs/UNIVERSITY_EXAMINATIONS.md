# University examination workflows

The university examination lifecycle is part of the shared OneCore Education API and tenant identity model. It is not a separate service or database.

## Lifecycle

1. Registry schedules an examination against an existing semester and academic unit.
2. Registry opens the registration window. Students self-register; registry staff may register a candidate or approve an ineligibility override with a mandatory reason.
3. Eligibility is evaluated from active student status, registered course unit, and attendance percentage against the examination threshold. Candidate decisions are retained in the registration record.
4. Assigned lecturers create assessment components. The total component weighting must not exceed 100%.
5. Assigned lecturers enter marks only for eligible candidates. Scores cannot exceed each component's maximum.
6. Registry closes marking when every eligible candidate has a mark. Examination moves to moderation after all components are closed.
7. A different authorised moderator approves or rejects each mark. Rejected marks can be reopened for correction; the examination returns to marking until corrections are completed.
8. A moderator/registry approver approves each assessment. The original marker cannot approve their own marks or approve an assessment containing marks they entered.
9. Registry publishes results only when every assessment is approved and the weights total exactly 100%. The publisher cannot be a marker for that examination.
10. Students can read only their own published results. Lecturers are restricted to units assigned to them.

## API

Base path: `/api/v1/education/examinations`

| Operation | Endpoint |
| --- | --- |
| List and create examinations | `GET/POST /` |
| Advance examination lifecycle | `PATCH /{exam_id}/status` |
| Register candidate | `POST /{exam_id}/registrations` |
| List candidate eligibility | `GET /{exam_id}/registrations` |
| List/create assessment components | `GET/POST /{exam_id}/assessments` |
| Enter marks | `POST /assessments/{assessment_id}/marks` |
| Close marking | `POST /assessments/{assessment_id}/close-marking` |
| Reopen rejected marks | `POST /assessments/{assessment_id}/reopen` |
| Moderate a mark | `POST /assessments/{assessment_id}/moderation/{mark_id}` |
| Approve an assessment | `POST /assessments/{assessment_id}/approve` |
| Publish results | `POST /{exam_id}/publish` |
| Read published results | `GET /results` |

## Access control and data safety

- Every examination, candidate, assessment, mark and result is owned by `organization_id` and `branch_id`.
- PostgreSQL RLS is enabled and forced by Alembic revision `0170_education_examinations`; tenant and restrictive branch-scope policies are installed for the OneCore runtime roles.
- API endpoints use the active OneCore membership, existing permission catalogue, branch access checks and audit-event stream.
- Students are bound to their own student record; lecturers must hold a matching active assignment; registry and moderation actions require their existing role and permission.
- Candidate overrides, mark moderation, assessment approval and publication are audited.

## Grade bands

The initial implementation uses a common percentage scale: A (70–100, Distinction), B (60–69.99, Credit), C (50–59.99, Pass), D (40–49.99, Pass), F (below 40, Fail). Institutional grading rules should be configured as a tenant policy before production use if the university uses a different scale.

## Verification required before production

Run API and frontend tests, Alembic upgrade/downgrade round-trip, PostgreSQL tenant/branch RLS tests, and end-to-end UAT using at least two tenants and multiple branch scopes. Confirm the university's approved grading scale, attendance policy, special/supplementary examination rules, result amendment process and transcript integration before enabling publication in production.
