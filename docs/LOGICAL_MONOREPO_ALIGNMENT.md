# OneCore repository and deployment architecture

**Verified baseline:** 18 November 2026

This repository is the coordinated OneCore Digital Hub monorepo. The source tree, deployment configuration and current Render service all identify `apps/api/` as the shared FastAPI backend. Do not follow older descriptions that place the active API in a separate repository.

## Canonical source and deployment boundaries

| Area | Canonical location | Responsibility |
| --- | --- | --- |
| Lovable-managed frontend source | `src/` | Public site, customer workspace, support, developer routes and protected administration UI |
| Deployed frontend mirror | `apps/web/` | Vercel build source; synchronized from root frontend files by `.github/workflows/sync-lovable-frontend.yml` |
| Shared backend | `apps/api/` | FastAPI application, API routers, domain services, authorization, SQLAlchemy models, Alembic migrations, integrations and tests |
| Shared packages | `packages/` | Cross-boundary contracts, types and validation where already established |
| Deployment | `render.yaml`, `render.staging.yaml`, `render.ai-worker.yaml` | Existing Render API, isolated staging blueprint and internal AI worker blueprint |
| Frontend deployment | Existing Vercel project | One frontend deployment; no separate public, customer, organisation or administrator portals |
| Database | Existing production Supabase PostgreSQL | System of record; schema changes are owned by the backend Alembic migration chain |

## Frontend source-of-truth rules

- Make frontend feature changes in root `src/` first.
- `apps/web/` is a deployment mirror, not a second independently maintained source of truth.
- The synchronization workflow mirrors only safe, non-divergent files. It must not use destructive deletion or overwrite independently diverged app files.
- When the sync workflow skips a divergent destination, reconcile it deliberately and preserve app-only files.
- Keep public route definitions centralized in `src/lib/site.ts`. Customer workspace and administrator routes remain private and must not be added to public navigation, search or sitemaps.
- All browser API calls use the shared `src/lib/api.ts` client and the configured public API origin. Never expose database credentials, service-role keys, signing secrets or provider credentials in browser variables.

## Backend and database ownership

- `apps/api/app/main.py` is the FastAPI application entry point. Required routers must be registered there.
- `apps/api/app/` owns server-side identity integration, membership and tenant context, branch scope, permissions, module entitlements, business operations, integrations and audit records.
- `apps/api/migrations/versions/` is the application's Alembic migration history and schema source of truth. The Supabase dashboard migration registry is separate and must not be treated as a replacement for Alembic's `alembic_version` table.
- Production migrations must not be applied as a substitute for isolated staging. Use backward-compatible migrations and verify upgrade, downgrade/re-upgrade, tenant isolation and recovery in an isolated database first.
- Browser code and AI workers must never receive production database credentials. The API is the only business-data access boundary.

## Render topology

- Keep the existing Render web service `onecore-digital-hub` as the only public OneCore API.
- Its current Docker context is `apps/api` and its health check is `/ready`.
- The AI worker is an internal background process in the same Render project. It polls the existing API's authenticated HTTPS worker endpoint and must not receive database, migration, AI-provider or user-signing credentials.
- `render.yaml` declares the AI worker, but a Blueprint declaration is not proof that the worker resource has been provisioned. Verify the Render resource inventory before claiming it is running.
- Keep `ONECORE_AI_AGENT_EXECUTION_ENABLED=false` until isolated staging acceptance, approval and release evidence are complete.
- Do not create another API, database, AI product or deployment project.

## Vercel topology

- Keep the existing Vercel project and canonical OneCore domain.
- The existing deployed frontend is built from the `apps/web/` mirror. Do not create separate frontend projects for support, developers, customer workspaces, organisation administration or Superadmin.
- Preserve existing production aliases, environment variables, redirects and API origin. Preview readiness is not production promotion evidence.

## Current operational caveats

The following were observed during the 18 November 2026 implementation audit; re-check before each release:

- The production Supabase project is active and healthy. The production Alembic revision observed during the audit is `0105_pos_peripheral_delivery_retry_lease`.
- All 203 public base tables observed during the audit had RLS enabled and forced.
- No Supabase development branch or Render PostgreSQL instance was present in the connected account inventory.
- The existing Render API is on the Free plan. The AI worker blueprint exists, but no AI worker resource was present in the Render service inventory. The identity-email worker is provisioned as a Free web service rather than the declared always-on background worker; its logs show a clean shutdown after roughly ten minutes, so continuous delivery must not be assumed.
- The latest inspected GitHub Actions jobs failed before recording executable steps. Do not interpret a runner-empty job as a passing or failing application test.
- Vercel reported its Free-plan deployment quota exceeded (more than 100 deployments in 24 hours) on a recent PR preview. Do not repeatedly trigger preview deployments until the quota window resets or the account's deployment capacity is increased.
- Supabase performance advisors reported unindexed foreign keys and other index/RLS policy optimisation findings. Review them individually; do not apply bulk production changes.

## Change and release rules

1. Inspect this repository's `AGENTS.md` and module-specific instructions before editing.
2. Reuse existing API routes, identity, tenant/branch context, permissions, entitlements, database models and provider adapters.
3. Implement and test missing backend contracts before connecting frontend controls.
4. Test both permitted and denied access, including cross-tenant and cross-branch cases.
5. Do not replace real API calls with mock data or mark a route complete merely because it renders.
6. Keep secrets in the appropriate hosting provider's secret store. Document variable names, never secret values.
7. Do not promote to production until required CI, migration, security, backup/restore, deployment and end-to-end release gates pass.
8. Preserve existing URLs, authentication contracts, data and hosting topology unless a separately reviewed, backwards-compatible change is necessary.
