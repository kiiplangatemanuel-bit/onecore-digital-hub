# OneCore Digital Hub — Web

Vercel deploys this TanStack Start frontend from the `apps/web` project root.

**Canonical source:** make frontend changes in the repository-root `src/` tree. The GitHub Actions `sync-canonical-frontend` workflow mirrors the frontend source and build configuration into this Vercel deployment directory.

## Local development

```bash
bun install --frozen-lockfile
cp .env.example .env.local
bun run dev
```

Set `VITE_ONECORE_API_URL` to the public origin of the OneCore FastAPI service. All authenticated data access is routed through `src/lib/api.ts`; browser clients must never receive database credentials or service-role keys.

## Build and verification

```bash
bun run lint
bun run test
bun run build
```
