# API, schema and data-contract intelligence

## API inventory
The shared backend is the FastAPI application in `apps/api/`. Router registration in `apps/api/app/main.py` is the starting inventory, not the sole authority: inspect included routers, subrouters and dependencies. Generate an OpenAPI snapshot from the application in a controlled test environment and compare it on every release.

For every endpoint capture:
- HTTP method and canonical path.
- Router/module, operation ID, summary and API version.
- Authentication mechanism and required role/permission.
- Organisation and branch context requirements.
- Request body, path/query parameters, validation constraints and examples with synthetic data only.
- Response schema, status codes and error semantics.
- Idempotency, pagination, sorting, filtering and concurrency behavior.
- Database tables read/written, RLS policies and audit events.
- Approval/state transition and downstream events.
- Source commit, route file/symbol and tests.

## Schema inventory
Extract SQLAlchemy models, Pydantic request/response models, Alembic revisions, indexes, uniqueness constraints, foreign keys and RLS policies. Build a migration dependency graph from Alembic revision identifiers. Never infer deployed schema from the latest migration file: compare it with environment migration evidence.

## Data classification
- Public: published public articles and marketing content.
- Internal: platform runbooks and non-sensitive implementation notes.
- Tenant confidential: organisation records, private articles, business configuration.
- Restricted: credentials, identity secrets, clinical/health records, payroll, KYC and financial account details.
- Secret: passwords, API tokens, signing keys, database URLs, private keys. Do not index values.

## Contract consistency checks
1. Route exists and is registered.
2. Request/response schema matches actual handler behavior.
3. Permission dependencies and tenant/branch filters are present.
4. Referenced tables exist in the migration chain.
5. RLS enabled and forced where required; policies tested for cross-tenant access.
6. State transitions and idempotency are covered by tests.
7. Financial writes emit audit events and reconcile to ledger controls.
8. Frontend client uses the correct route and does not treat placeholder payloads as production facts.
9. OpenAPI changes are reviewed and compatibility impact recorded.

## API answer policy
Never fabricate endpoint names, payload fields, status codes or permission keys. If OpenAPI is not current or the endpoint is not found in code, state this and direct the developer to the relevant route/schema. Examples must use fake IDs and synthetic values.


## OneCore AI knowledge endpoints
- `GET /api/v1/ai/repository/search?q=...`: authenticated, membership-scoped repository search with source path, line range and commit citations.
- `GET /api/v1/ai/hosting/diagnose?hostname=...`: authenticated, read-only DNS and TLS diagnostics; no DNS/provider mutations.
- `POST /api/v1/ai/chat`: uses published platform KB articles and the versioned repository index; returns a `sources` metadata array.
- `POST /api/v1/knowledge-base/platform/corrections`: Root Superadmin submits an unpublished evidence-backed correction.
- `POST /api/v1/knowledge-base/platform/corrections/{id}/approve`: a different Root Superadmin approves and publishes the correction.
