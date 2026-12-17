# OneCore Digital Hub — Web

Vercel deploys this frontend from the `apps/web` project root.

**Canonical source:** `apps/web/src/` is the single canonical frontend source tree.

## Local development

```bash
bun install --frozen-lockfile   # from repository root
cp .env.example apps/web/.env.local
bun run --cwd apps/web dev
```

Set `VITE_ONECORE_API_URL` to the public origin of the OneCore FastAPI service. All authenticated data access is routed through `apps/web/src/lib/api.ts`; browser clients must never receive database credentials or service-role keys.

## Build and verification

```bash
bun run lint
bun run test
bun run build
```
