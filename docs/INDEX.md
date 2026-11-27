# OneCore Documentation Index

## Engineering
- [Developer Guide](./DEVELOPER_GUIDE.md) — architecture, local development, implementation rules, testing and releases.
- [QA Release Gates](./QA_RELEASE_GATES.md) — definition of done, module traceability, payroll/POS/security acceptance and release decisions.
- [Current Release QA Status](./QA_CURRENT_RELEASE_STATUS.md) — 22-module coverage, production blockers, migration findings and release gates.
- [75-Category Acceptance Register](./UNIFIED_PLATFORM_75_CATEGORY_ACCEPTANCE.md) — full product-category acceptance baseline and evidence status.
- [Frontend Completeness Matrix](./FRONTEND_COMPLETENESS_MATRIX.md) — current frontend coverage and known gaps.
- [Workspace Modules](./WORKSPACE_MODULES.md) — authenticated module routes and API workflow contracts.

## OneCore BOS strategy and baseline
- [OneCore BOS Master Implementation Blueprint](./ONECORE_BOS_MASTER_IMPLEMENTATION_BLUEPRINT.md) — target architecture, preservation decisions, connected business lifecycles, phased roadmap and release gates.
- [OneCore BOS Baseline Assessment](./ONECORE_BOS_BASELINE_ASSESSMENT.md) — source-backed repository findings, P0 blockers and architecture decisions as assessed on 23 November 2026.
- [Phase 5 — Enterprise Operations](./PHASE_5_ENTERPRISE_OPERATIONS.md) — mobile/accessibility, offline POS, physical hardware, performance/security, disaster recovery and customer acceptance gates.
- [Phase 5 Implementation](./PHASE_5_IMPLEMENTATION.md) — implemented API performance probe, CI measurements, backup/restore timing and verification boundaries.

## Setup and operations
- [System Setup and Operations](./OPERATIONS_SETUP.md) — hosting, environment configuration, migrations, monitoring, backups and rollback.
- [Hardware Integration](./HARDWARE_INTEGRATION.md) — printers, local bridges, Bluetooth/USB/network devices and payment terminals.
- [PostgreSQL Backup and Restore Runbook](./POSTGRES_BACKUP_RESTORE_RUNBOOK.md) — safe backup verification, isolated restore and post-restore checks.

## End users
- [User Guide](./USER_GUIDE.md) — sign-in, workspace, HR/payroll, POS, payments, printers and troubleshooting.
- [Administrator Guide](./ADMINISTRATOR_GUIDE.md) — organization setup, staff permissions, subscriptions, payroll approvals, hardware, AI and incident response.

## Corporate knowledge system
- [Documentation Centre](./ONECORE_DOCUMENTATION_CENTRE.md) — audience boundaries, approval lifecycle, current library inventory, RLS and release checks.
- [Corporate Knowledge System Specification](./KNOWLEDGE_SYSTEM_PRODUCT_SPEC.md) — public, organization, developer and Superadmin spaces; tutorials, media, Kiswahili, related articles and approved-documentation assistant.

## OneCore AI knowledge foundation
- [Knowledge Foundation](./onecore-ai/README.md) — curated platform knowledge, module/workflow maps, API/schema contracts, security, accounting, developer and hosting intelligence, learning governance and evaluation.
- [Knowledge implementation plan](./onecore-ai/AI_KNOWLEDGE_IMPLEMENTATION_PLAN.md) — repository indexing, RAG integration, evaluations and independent product extraction milestones.

## Domain references
See `apps/api/docs/` for detailed API and operational contracts, including POS, finance/payroll, AI, payments, security, migrations and deployment notes.

## Status discipline
Documentation describes intended workflows and known implementation boundaries. A guide is not proof that an integration is deployed or certified. Check the QA release gates and current deployment evidence before using a feature in production.
