# OneCore repository architecture

## Migration rule: preserve the current frontend

The repository root remains the deployable Lovable/TanStack Start frontend. This is intentional: Lovable is connected to the root project and its generated route tree, package configuration, and design system must remain in place. Treat the root as the logical `apps/web` application until a separately tested migration proves that moving it will not break Lovable synchronization or Vercel deployment.

No existing frontend routes, components, styles, assets, design tokens, or route-generation files are moved or restyled by this structure change.

## Target boundaries

```text
onecore-digital-hub/
├── src/                         # Existing frontend (logical apps/web)
│   ├── routes/                  # Existing TanStack file routes
│   ├── components/              # Existing UI and site components
│   ├── lib/                     # API client, public site registry, utilities
│   └── test/                    # Frontend tests
├── packages/
│   └── contracts/               # Shared, versioned API/domain contracts
├── services/
│   └── onecore-api/             # Integration boundary for existing backend
├── database/                    # Database ownership and migration guidance
├── infrastructure/              # Deployment, environments and operations
├── scripts/                     # Safe local/CI maintenance scripts
├── docs/                        # Architecture, API and module documentation
└── .github/workflows/            # CI checks and release automation
```

The backend remains the existing OneCore API service. This repository must not create a second competing API or silently replace existing backend behavior.

## Application/module boundaries

The frontend is a single-domain application. Public pages, customer workspace and private administration are route groups in the same website, not independent portals.

- Public site: products, solutions, pricing, developers, documentation, support, trust, community, events, status, partners and careers.
- Customer workspace: billing/subscriptions, invoices/payments, finance, HR/payroll, CRM, inventory/POS, procurement, files, reports and organization settings.
- Developer area: API credentials, webhooks, documentation and integration status.
- Superadmin: private route group only; never add it to public navigation, search, sitemap or public route registries.

Every protected operation must be authorized by the backend. Frontend route guards are for navigation only and are not a security boundary.

## Integration rules

1. Frontend requests continue through `src/lib/api.ts` and `VITE_ONECORE_API_URL`, using the existing `/api/v1` API prefix.
2. API contracts are documented in `packages/contracts`; endpoint behavior is only declared after it is confirmed by the backend.
3. Missing API configuration or unavailable endpoints must produce explicit unavailable/not-connected states, never seeded demo records.
4. Tenant identity and permissions are established and checked server-side. A client-supplied organization header is context, not proof of authorization.
5. Database schema and migrations are owned by the backend/database project and are not duplicated here.
6. Secrets stay in deployment secret stores, never in source control or browser bundles.

## Safe migration sequence

1. Keep the current root frontend and visual design unchanged.
2. Establish shared API/domain contracts and module ownership.
3. Integrate each module against verified backend endpoints.
4. Add contract, permission, tenant-isolation and end-to-end tests.
5. Only consider moving the frontend under `apps/web` after Lovable and Vercel have been explicitly reconfigured and a parity build has passed.

## Acceptance checks

- Existing frontend routes, visual components and CSS remain untouched.
- Existing root scripts and lockfile remain authoritative.
- CI runs lint, unit tests and a production build.
- No mock API or demo database is introduced.
- Private routes remain absent from public navigation/search/sitemap.
- Every module has an API owner, authorization model, data contract and test plan before being called functional.
