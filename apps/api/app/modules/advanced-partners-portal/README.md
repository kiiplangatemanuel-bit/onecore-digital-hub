# Advanced Partners Portal

Master specification category: **59**

## Source scope
partners.onecore.co.ke: applications, verification/docs/agreements/approval/activation/suspension/renewal; partner profiles/teams; referral links/leads/onboarding/sales pipeline/commissions/statements/payout requests/history/analytics/resources/training/certification/docs/support/announcements/fraud monitoring/approvals/audit.

## Implementation status
Partial foundation implemented; this is not yet a complete production partner programme.

### Implemented
- Standalone partner applicant identity registration with email verification.
- Private partner application records and owner-only application status access.
- Platform-admin-only application review with constrained submitted, under-review, approved, rejected and suspended transitions.
- Shared OneCore authentication and session foundation; applicants receive no organization, API-key or customer-data permissions by default.

### Remaining before full production acceptance
- Partner organization activation and role/membership provisioning after approval.
- Partner profiles and teams, referral links, lead onboarding and sales pipeline.
- Commission calculation, statements, payout requests and payout history.
- Partner analytics, resources, training, certification, documentation and support.
- Fraud monitoring, approvals, audit reporting and a complete Superadmin review interface.
- End-to-end tests, email delivery verification, monitoring, backup/restore, staging/UAT and release approval.

## Required implementation
- Define domain entities, constraints, indexes and migrations.
- Add domain services and versioned API routes.
- Enforce tenant, branch and role authorization at the service layer.
- Add validation, approval workflows, audit events and idempotency where needed.
- Build responsive user/admin workflows and accessible states.
- Add unit, integration, security and end-to-end tests.
- Add monitoring, retention, backup/restore and operational documentation.
- Complete sandbox/UAT and release approval for external dependencies.
