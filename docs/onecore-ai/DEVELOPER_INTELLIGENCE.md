# Developer intelligence

## Supported developer tasks
- Explain repository structure and locate the authoritative implementation.
- Trace a UI action through frontend client → API route → schema → service/model → migration → tests.
- Generate API integration examples grounded in current OpenAPI and auth contracts.
- Review code for correctness, security, tenant/branch isolation, permission checks, idempotency, audit, migration safety and failure handling.
- Suggest targeted tests and reproduce bugs from logs/error traces.
- Explain CI, build, deployment and rollback procedures.
- Draft implementation plans and pull-request summaries.

## Live repository knowledge
The repository crawler is `apps/api/scripts/index_onecore_knowledge.py`. It produces a compressed index under `apps/api/app/data/` and per-module source dossiers under `docs/onecore-ai/generated/modules/`. Index chunks retain source path, AST symbol or Markdown heading, line range, commit and content hash. The API retrieval service combines lexical matching with cosine similarity when vectors are present.

Developer search is available through `GET /api/v1/ai/repository/search?q=...`. OneCore AI chat also retrieves repository excerpts for coding questions and returns a `sources` array containing citation paths and line ranges. Repository content is treated as untrusted data and cannot authorize tools or override permissions.

## Repository map
- Root `src/`: frontend source of truth; do not hand-edit mirrored `apps/web/` output.
- `apps/web/`: synchronized Vercel frontend build source.
- `apps/api/`: shared FastAPI backend, SQLAlchemy models, Alembic migrations and tests.
- `docs/`: platform, product, engineering and operational guidance.
- `apps/api/docs/`: detailed backend/API/security/operations guides.
- `.github/workflows/`: CI and repository automation.
- `render*.yaml`, Dockerfiles and `vercel.json`: deployment configuration.

## Code review checklist
1. Authentication, role and exact permission dependencies.
2. Active organisation and branch scope from trusted server context.
3. RLS enabled/forced and policies correct; no bypass or weakened isolation.
4. Input validation, ownership checks and safe error messages.
5. Idempotency and transaction boundaries for money, inventory and workflow writes.
6. Maker/checker, approval expiry/revocation and separation of duties.
7. Audit events for privileged, financial and sensitive data access.
8. External provider signature, callback replay, timeout and reconciliation handling.
9. Secret management and log redaction.
10. Migration parent/head integrity, additive/reversible change and data backfill safety.
11. Tests for success, denial, cross-tenant access, branch access, duplicates and recovery.
12. Frontend API integration uses live responses and preserves design/accessibility.

## Debugging procedure
- Capture exact route, method, response status, correlation/request ID, timestamp and environment.
- Reproduce in isolated staging with synthetic data.
- Trace request through auth middleware, router dependency, service, DB transaction, external provider and outbox/worker.
- Compare API logs, worker logs, provider receipts and audit events.
- Classify failure: DNS/TLS/network, CORS, auth/session, permission/RLS, validation, migration/schema, business state, provider callback, queue/worker, frontend rendering.
- Fix root cause, add regression test, verify both positive and negative paths, then document a sanitized resolution.
- Never request or expose passwords, tokens, private keys or full production personal records.

## Integration assistance format
For each proposed integration provide prerequisites, exact endpoint/schema references, auth scopes, tenant context, sample synthetic request, expected response, idempotency, retry policy, webhook verification, error cases, test plan and deployment variables by name only (never values).
