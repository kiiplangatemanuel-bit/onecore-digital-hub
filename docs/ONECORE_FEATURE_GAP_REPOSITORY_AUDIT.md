# OneCore Feature Gap Repository Audit — G0

Audit date: 15 December 2026
Audit branch: feature/appkings-capability-gap-plan
Compared against: feature/corporate-management-suite
Purpose: establish repository evidence before feature implementation.

## 1. Findings and evidence

This is a path-level repository audit. Presence of a route, test or module manifest is evidence of a code foundation only; it is not proof of full end-to-end completion or production readiness. The next engineering increment must inspect each relevant implementation and run its tests before changing it.

| Capability | Existing repository evidence | Initial finding |
|---|---|---|
| Business Intelligence | `apps/api/app/api/business_intelligence.py`; `apps/api/tests/test_business_intelligence.py`; module `advanced-business-intelligence/module.json` | API and tests exist; manifest status is scaffold and calls for domain/UI/authorization/UAT completion. Extend existing BI rather than create another analytics service. |
| Document Centre / Records | `apps/api/app/api/document_center.py`; `document_center_exports.py`; `apps/api/app/workers/document_lifecycle.py`; tests `test_document_center.py`, `test_document_center_exports.py`, `test_document_lifecycle.py` | Operational document foundations exist. The enterprise records module manifest is scaffold; retention, legal hold, authorized disposal, integrity and lifecycle coverage must be audited and completed. |
| Support / Help Desk | `apps/api/app/api/support.py`; migrations 0048, 0054, 0055, 0113–0118 and later support security revisions; `apps/api/app/workers/support_sla_alerts.py`; `support_email_outbox.py`; `apps/api/tests/test_support.py`; `apps/web/src/routes/app.support.tsx` | Ticketing, SLA, notifications and worker foundations exist. Advanced support portal manifest is scaffold; inspect coverage for incident/problem/change, knowledge base, CSAT, chat/email ingestion and enterprise queues. |
| CMS | `apps/api/app/api/public_homepage_media.py`; `apps/web/src/components/site/PublicSiteContentSlot.tsx`; `HomepageMediaPanel.tsx`; module manifests `central-cms`, `central-superadmin-cms-and-ecosystem-administration`, `multilingual-cms` | Public content/media foundations exist; CMS manifests are scaffold. Full content lifecycle, authoring, approvals, scheduling, localization and revision management are not established by the inspected paths. |
| Media Management | `apps/api/app/api/public_homepage_media.py`; `apps/web/src/components/superadmin/HomepageMediaPanel.tsx`; `media-library-and-digital-asset-management/module.json` | Narrow homepage media capability exists; broad DAM module is scaffold. |
| Mobile / Hardware | `mobile-applications-and-hardware-integration/module.json` | Manifest is scaffold. No dedicated production device registry/hardware adapter workflow was identified in this path audit. |
| Shared notifications / integrations | `apps/api/app/api/integration_registry.py`; `apps/api/app/core/integration_registry_models.py`; `apps/api/app/services/integration_credentials.py`; `apps/api/app/services/workflow_notifications.py`; notification workers and provider-security tests | Strong shared foundation exists. SMS/USSD/shortcode provider-specific features and consent/spend controls need a separate provider capability audit. |
| Fleet Management | No dedicated fleet module/API/test paths identified in the repository tree search | Treat as new capability; first inspect asset/inventory/procurement/employee/finance services for reusable contracts. |
| Agricultural Production | No dedicated agriculture module/API/test paths identified in the repository tree search | Treat as new capability; build on inventory lots, procurement, workforce and sales. |
| E-Dairy | No dedicated dairy module/API/test paths identified in the repository tree search | Treat as new capability; build on supplier, inventory lot, quality, finance and integration services. |
| Library Management | No dedicated library module/API/test paths identified in the repository tree search | Treat as new capability inside Education Management; link to existing learner/staff records. |
| Academic Administration | `apps/api/app/api/school_advanced.py`; `apps/api/app/web/school_advanced.html`; `apps/api/tests/test_school.py`; `test_school_postgres_acceptance.py`; education fee acceptance docs | Existing school/education foundations exist. Full institutional scope (curriculum, examinations, timetabling, transcripts, research, hostel/catering and library) requires detailed route/model audit. |
| Pension Administration | No dedicated pension module/API/test paths identified in the repository tree search | Treat as new capability; reuse payroll and Finance, subject to jurisdiction-specific legal/actuarial review. |
| Risk-Based Supervision | No dedicated supervisory module/API/test paths identified in the repository tree search | Treat as new capability inside Financial Institutions; reuse documents, workflows, audit and reporting with strict institution separation. |

## 2. Shared services to reuse

Confirmed repository paths to inspect before implementation:
- Integration registry: `apps/api/app/api/integration_registry.py`, `apps/api/app/core/integration_registry_models.py`.
- Integration credentials: `apps/api/app/services/integration_credentials.py`.
- Workflow notifications: `apps/api/app/services/workflow_notifications.py`, `apps/api/app/workers/workflow_notification_delivery.py`.
- Documents: `apps/api/app/api/document_center.py`, `apps/api/app/api/document_center_exports.py`.
- Support: `apps/api/app/api/support.py`.
- BI: `apps/api/app/api/business_intelligence.py`.
- Education: `apps/api/app/api/school_advanced.py`.
- Inventory: `apps/api/app/services/inventory.py`, `apps/api/app/core/inventory_models.py`.
- SACCO/member finance: `apps/api/app/api/sacco.py`, `sacco_loans.py`, `apps/api/app/services/sacco_membership.py`, `sacco_loans.py`.
- Healthcare accounting bridge: `apps/api/app/services/healthcare_accounting.py`.

## 3. Migration and release controls

- Current mainline migration history contains multiple historical merge revisions; do not assume the next revision number or parent head.
- Before adding any migration, inspect `alembic heads` on the target branch and reconcile the full migration graph.
- Never infer a migration parent from the highest numeric filename.
- Test upgrade, downgrade and re-upgrade against disposable PostgreSQL and run the existing migration-head test.
- No production database changes are part of this audit.

## 4. Next implementation sequence

1. Complete code-level review of document lifecycle and access controls; close the enterprise records gap by extending the existing document centre.
2. Complete code-level review of support API, SLA workers and portal; extend existing support ticketing to the advanced help desk scope.
3. Review BI metric definitions and authorization before adding executive analytics.
4. Review CMS/media foundations before building publishing and DAM workflows.
5. Implement device registry and communications adapters only after the existing integration/notification contracts are documented.
6. Start new domain modules (fleet, agriculture, dairy, library, pension, risk supervision) only after their shared dependencies and authoritative data owners are mapped.

## 5. Audit limitations

This G0 artifact records repository-tree evidence and known module-manifest statuses. It does not claim that all source files, runtime routes, frontend flows, RLS policies, migrations, or tests have been fully inspected or executed. Each capability implementation must complete that deeper review and attach CI/staging evidence before being marked complete.
