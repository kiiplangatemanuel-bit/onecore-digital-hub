# OneCore Digital Hub — Web

This is the OneCore Lovable-compatible TanStack Start frontend, deployed by Vercel from the `apps/web` project root.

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
