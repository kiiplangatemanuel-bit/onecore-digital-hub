# OneCore Digital Hub — Web

Vercel deploys this TanStack Start frontend from the `apps/web` project root.

**Lovable compatibility:** the root frontend remains the editing source for the connected Lovable project. The GitHub Actions `sync-lovable-frontend` workflow mirrors `src/`, `public/`, and the frontend build configuration into this directory. Make frontend changes in the root Lovable project so both copies remain aligned.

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
