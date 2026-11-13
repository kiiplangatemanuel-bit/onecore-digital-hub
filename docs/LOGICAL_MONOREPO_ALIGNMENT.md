# Logical monorepo alignment (deployment boundaries preserved)

## Decision

OneCore uses a coordinated multi-repository deployment today. The proposed `apps/web` + `apps/api` tree is the **logical target architecture**, not an instruction to move source code now.

- This repository remains the Lovable-connected TanStack Start frontend.
- The existing FastAPI backend remains in `kiiplangatemanuel-bit/onecore`, under `onecore-ecosystem/`.
- Vercel continues to build the frontend from this repository's existing root.
- Render continues to build the API from the backend repository's existing Render Blueprint and Docker context.
- Supabase remains the production PostgreSQL system of record used by the backend. Browser code must never receive database credentials or service-role keys.

Do not introduce a duplicate API, database schema, migration stream, or competing frontend entry point in this repository.

## Logical mapping to the proposed structure

| Proposed monorepo area | Current physical owner | Logical responsibility |
| --- | --- | --- |
| `apps/web/` | This repository: `src/`, `public/`, root Vite/TanStack configuration | Public website, customer workspace, developer experience, protected admin UI |
| `apps/api/` | Backend repository: `onecore-ecosystem/app/` | FastAPI application, domain services, authorization and persistence |
| `packages/ui/` | This repository: `src/components/` | Shared frontend components and design system |
| `packages/api-client/` | This repository: `src/lib/api.ts` | Typed frontend API transport and session-aware requests |
| `packages/contracts/` | This repository: `packages/contracts/` | Versioned request/response and domain contracts, only where verified |
| `packages/shared-types/` | Contracts package plus backend Pydantic schemas | Cross-boundary types; do not duplicate generated or authoritative schemas |
| `packages/validation/` | Frontend Zod schemas and backend Pydantic validation | Matching validation rules with server-side validation authoritative |
| `database/` | Backend repository: SQLAlchemy models and Alembic migrations | Schema ownership, migration history, seeds and database policies |
| `infrastructure/render/` | Backend repository: root `render.yaml` and Docker configuration | API deployment and health checks |
| `infrastructure/vercel/` | This repository: Vercel project configuration and build settings | Frontend deployment |
| `infrastructure/supabase/` | Backend database configuration and operational docs | Supabase connectivity, migration and backup guidance |
| `docs/` | Both repositories | Cross-repository architecture, API, security and runbooks |
| `.github/workflows/` | Each repository's own workflows | Frontend and backend CI run independently against their own source |

## Logical frontend modules

Keep the existing TanStack file-based route conventions. Organize code by domain within the current `src/` tree rather than introducing a parallel `apps/web/src` tree.

The proposed business areas (dashboard, billing, subscriptions, invoices, payments, finance, accounting, HR, payroll, CRM, inventory, POS, procurement, documents, reports, developers and customer administration) are logical feature boundaries. A module is not considered complete because a route, page or folder exists: it must call a verified API contract and show real loading, empty, success, unavailable and error states.

All backend calls continue through `src/lib/api.ts` using `VITE_ONECORE_API_URL` and the established `/api/v1` prefix. The variable is a public API origin only. Never put PostgreSQL URLs, Supabase service-role keys, signing secrets, M-Pesa, eTIMS or SHA credentials in `VITE_*` variables.

## Logical backend modules

The backend repository is authoritative for domain logic and persistence. Its FastAPI modules should map to the proposed domains (authentication, tenants, users, billing, subscriptions, invoices, payments, finance, accounting, HR, payroll, CRM, inventory, POS, procurement, documents, reports, developer API, support and superadmin) as implementation is verified. Provider adapters belong in backend integrations, not browser code.

The API must enforce tenant and branch scope, roles and permissions on every protected operation. Frontend guards are navigation aids only. Superadmin remains an unlisted, protected route group; hiding a URL is not an authorization control.

## Cross-repository contract

1. Backend route, request/response schema, authentication, tenant scope, permission checks, persistence and error behavior are verified before a frontend integration is marked connected.
2. The backend/database repository owns migrations. Do not create competing SQL migrations in this frontend repository.
3. Contracts are documented/versioned in `packages/contracts`; do not invent endpoint paths or payload fields.
4. If an API or provider integration is absent, show an explicit not-connected/unavailable state. Never substitute mock records or demo statistics.
5. CI in each repository must run its own lint, tests and production build. API contract and end-to-end tests validate the boundary between them.
6. Keep environment-specific origins and secrets in the appropriate hosting provider's environment/secret store.

## Physical monorepo migration gate

Do not move files into `apps/web` or `apps/api` until **all** gates pass:

- Lovable synchronization is tested against a non-production branch and its root/project settings are deliberately reconfigured.
- Vercel Root Directory, install/build commands, output settings, environment variables, previews and production deployment are updated and verified.
- Render Docker context, Dockerfile path, Blueprint, environment variables, health check and rollback path are updated and verified.
- Supabase migration ownership, connection configuration, backup/PITR and restore procedure are confirmed unchanged.
- CI passes from the proposed workspace layout, including frontend, backend, contract, tenant-isolation and security tests.
- Existing production URLs and customer workflows pass smoke tests; rollback to the current layout is documented and tested.

Until then, this logical mapping is the architecture contract. Preserve the existing physical deployment boundaries.
