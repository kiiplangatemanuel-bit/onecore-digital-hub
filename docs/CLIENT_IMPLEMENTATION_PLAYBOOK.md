# OneCore Client Implementation Playbook Library

This library records a repeatable implementation method for OneCore client engagements. It is informed by publicly described enterprise software delivery practices (discovery, solution design, configuration, migration, testing, training, commissioning and ongoing support). It does not reproduce or claim access to any competitor's confidential internal procedures.

## Standard implementation lifecycle

1. **Discover and scope** — establish business outcomes, sponsor, stakeholders, user groups, current processes, data sources, compliance context, constraints and acceptance criteria.
2. **Architect the solution** — map product and modules, dependencies, roles, branches, workflows, integrations, hosting, domain, security controls, delivery milestones and responsibilities.
3. **Configure and provision** — use the approved OneCore Product & Client Centre workflow; configure the tenant, package, modules, branding, branches, initial administrator and approved integration assignments.
4. **Migrate and validate data** — approve source-to-target mappings, clean and import data, reconcile counts/totals, record exceptions and obtain customer validation.
5. **Test and train** — execute role-based functional, integration, security and tenant-boundary tests; complete user acceptance and administrator/end-user training.
6. **Commission and go live** — verify sign-offs, backups, support contacts, escalation, domain/TLS, communications, rollback and operational readiness before activation.
7. **Operate and improve** — manage incidents, support, maintenance, adoption, change requests, renewals and periodic service reviews.

## Industry reference playbooks

### Education and university
- Configure institution type, campuses/branches, academic year, calendar, faculties/departments, programmes, classes, grading and student/staff roles.
- Validate admissions and student records, fees, finance opening balances, academic workflows, student portal branding and approved external integrations.
- Obtain registrar, finance, ICT and executive acceptance.

### Healthcare
- Confirm facility type, departments, clinical workflows, role permissions, privacy and data-handling requirements, inventory, billing and reporting.
- Confirm required encryption configuration and provider readiness before provisioning or integration.
- Obtain clinical, finance, ICT and privacy-owner acceptance.

### SACCO and financial services
- Configure membership, products, fees, accounting structure, maker-checker approvals, finance roles, statements and reconciliation workflows.
- Reconcile opening balances and verify transaction authorization, audit and payment-provider readiness.
- Obtain finance and governance sign-off.

### Corporate and enterprise
- Configure legal entities, branches, departments, HR, procurement, inventory, CRM, finance, documents, approvals and management reporting.
- Import master data and validate approval matrices and reporting with department owners.

### Custom software and ICT
- Agree requirements, user journeys, architecture, data ownership, environments, milestones, integrations, security review, acceptance criteria, deployment, documentation and support boundaries.

## Mandatory evidence before go-live
- Approved scope, solution design and responsibilities.
- Tenant, package, modules, branches, roles and branding configuration review.
- Data migration mapping, reconciliation and customer acceptance.
- Functional, integration, access-control and tenant-isolation test evidence.
- Training and administrator handover record.
- Backup/recovery, support/escalation, rollback and go-live approval.

## Governance
- Do not store passwords, API secrets or raw credentials in implementation notes.
- Store only approved secret-manager references for integrations.
- Keep customer data tenant-scoped; platform support access must remain permissioned and audited.
- Do not mark an integration connected without a provider-specific successful verification.
- Treat the templates as starting points: every engagement must be tailored and approved by the client.


## Persisted per-client delivery tracking

The Superadmin Client Implementation area stores a checklist for each provisioned client. An authorized Superadmin initializes the seven-stage checklist once; repeated initialization is idempotent. Each task records its state, implementation notes, an evidence reference, the last updater and (when independently approved) the approver and approval timestamp.

- Task states: not started, in progress, blocked, completed and approved.
- Only completed tasks with a non-empty evidence reference can be approved.
- The person who last updated a task cannot approve that same task.
- Approved tasks are immutable; create a follow-up task for subsequent work.
- Evidence references should point to access-controlled records (for example a ticket or vault reference). Do not paste credentials, patient data, student records or other sensitive data into notes.
- This is evidence-reference tracking, not binary file upload or a document repository. The referenced system remains the authoritative evidence store.
