# OneCore AI Knowledge Foundation

This directory is the version-controlled, reviewable knowledge source for OneCore AI. It is designed for retrieval-augmented generation (RAG), developer assistance, operations support and future product extraction. It is not a claim that every described workflow is deployed or production-certified.

## Knowledge packs
- [Architecture and ingestion](ARCHITECTURE.md)
- [Module catalogue](MODULE_CATALOGUE.yaml)
- [Workflow map](WORKFLOW_MAP.md)
- [API and data contracts](API_AND_DATA_CONTRACTS.md)
- [Permissions, tenant boundaries and safety](SECURITY_AND_PERMISSIONS.md)
- [Accounting effects](ACCOUNTING_EFFECTS.md)
- [Developer intelligence](DEVELOPER_INTELLIGENCE.md)
- [Hosting and deployment intelligence](HOSTING_INTELLIGENCE.md)
- [Continuous learning governance](CONTINUOUS_LEARNING.md)
- [Evaluation suite](EVALUATION.md)
- [Independent product architecture](INDEPENDENT_PRODUCT_ARCHITECTURE.md)
- [Source manifest](SOURCE_MANIFEST.yaml)

## Ground truth and status labels
Every answer and indexed chunk must retain source path, commit/ref, source hash, last indexed time, audience, tenant scope and implementation status. Use these statuses:
- `verified_implemented`: supported by current code and automated tests.
- `documented_contract`: documented, but current code/test evidence has not been confirmed.
- `partially_implemented`: only some workflow stages or integration paths exist.
- `planned`: design intent only.
- `unverified`: evidence is absent, stale or contradictory.

Do not upgrade a status because a feature appears in a menu, catalogue, migration, draft document or user conversation. Production capability requires deployment and acceptance evidence.

## Initial repository anchors
- Root `README.md`: platform architecture, security, domain catalogue and cross-module flows.
- `docs/INDEX.md`: documentation index and release-status discipline.
- `docs/WORKSPACE_MODULES.md`: workspace routes and frontend/API workflow boundaries.
- `docs/DEVELOPER_GUIDE.md`, `docs/QA_RELEASE_GATES.md`, `docs/QA_CURRENT_RELEASE_STATUS.md`.
- `apps/api/app/main.py`: authoritative API router registration.
- `apps/api/app/api/`, `apps/api/app/core/`, `apps/api/migrations/versions/`, `apps/api/tests/`.
- `src/`: frontend source of truth; `apps/web/` is synchronized deployment mirror.
- `render.yaml`, `render.ai-worker.yaml`, `vercel.json`, `.github/workflows/`.

- [Runtime operations](RUNTIME_OPERATIONS.md) — crawler commands, runtime endpoints, correction approvals and evaluation.

## Operating rule
Use this pack as the knowledge schema and curated overview. Runtime answers must retrieve current indexed repository sources and authorized tenant knowledge, cite them, and disclose gaps. Do not treat these documents as a substitute for source code, migrations, test output or deployment evidence.
