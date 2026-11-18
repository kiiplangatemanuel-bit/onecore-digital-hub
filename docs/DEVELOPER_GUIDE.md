# OneCore Developer Guide

## Product and architecture

OneCore is a single-domain, multi-tenant business platform. The supported topology is one customer-facing frontend, one shared FastAPI backend, a PostgreSQL database, and separately operated workers where asynchronous work is required.

- Frontend source of truth: `src/`. Do not hand-edit generated `apps/web/` copies.
- Backend: `apps/api/` (FastAPI, SQLAlchemy/Alembic).
- Frontend framework: React, TanStack Start/Router, Vite, TypeScript and Vitest.
- API access: shared authenticated API client; organization context is sent using `X-Organization-ID`.
- Hosting: Vercel frontend; Render API and workers; Supabase/PostgreSQL where configured.
- Public product origin: `https://onecore.co.ke`; API origin is configured independently.

Read the root README and `docs/WORKSPACE_MODULES.md`, `docs/FRONTEND_COMPLETENESS_MATRIX.md`, and the relevant `apps/api/docs/*.md` before changing a domain.

## Local development

1. Install the Node.js version declared by repository tooling and pnpm.
2. Install dependencies with `pnpm install --frozen-lockfile`.
3. Configure frontend environment variables from the deployment environment; never copy production secrets into local files.
4. Create an isolated development PostgreSQL database and configure the API database URL.
5. Install API dependencies using the repository's Python dependency/lock files.
6. Apply migrations with `cd apps/api && alembic upgrade head`.
7. Start the API using the repository's documented FastAPI entrypoint and start the frontend using `pnpm dev`.

Do not point local tests at production. Use synthetic tenant data and provider sandbox credentials.

## Useful checks

From the repository root:

- `pnpm lint`
- `pnpm test`
- `pnpm build`
- `pnpm web:build`
- `pnpm api:test`

For API migration validation: `cd apps/api && alembic upgrade head`, then verify the migration head and run the database/RLS tests. Use a disposable database for downgrade/upgrade or restore testing.

A command that cannot start because a CI runner is unavailable is **blocked**, not passed. Preserve test output and distinguish infrastructure failures from assertion failures.

## Implementation rules

- Use the canonical frontend source in `src/`; do not edit generated mirrors.
- Use typed request/response models and shared API client methods. Never replace API-backed records with demo fixtures in production UI.
- Enforce tenant, branch, role, permission and subscription entitlement checks in the backend for every read, write, export, background job and device command.
- Use explicit state transitions, idempotency keys, audit events and maker/checker approval for sensitive operations.
- Store provider credentials server-side. Hash device/API credentials at rest where supported. Never log access tokens, payment secrets, payslip contents or patient data.
- Treat external callbacks as untrusted: verify signatures/tokens, provider identifiers, amount, currency, status and replay protection.
- Keep migrations additive and reversible where practical. Test upgrade from the current production schema and backup restore before release.
- Use real provider sandbox responses; never infer payment success from a submitted reference or UI state.

## Payroll and payslip contract

Payroll must follow: approved time/attendance and adjustments → payroll calculation snapshot → submit → independent approval → payment batch → externally confirmed settlement → accounting posting and reconciliation. Payslips must be rendered from the immutable approved calculation snapshot, not recalculated from mutable employee data.

The workspace fetches payslip rows from `GET /payroll/runs/{id}/payslips` and downloads a server-generated PDF from `GET /payroll/runs/{id}/payslips.pdf`. The PDF route enforces organization membership, HR/payroll read permission, branch scope and approved/paid payroll status. Keep the PDF private/no-store and test content type, signature, attachment name, page breaks and denial for unauthorized users.

## Hardware and payment adapters

Read [Hardware Integration](./HARDWARE_INTEGRATION.md) and `apps/pos-bridge/README.md`. The local bridge implements loopback-only receipt printing through CUPS/Windows spool queues, private-LAN TCP 9100, paired Bluetooth SPP serial ports, configured BLE GATT profiles and cash drawer pulses. Linux systemd-user and Windows scheduled-task installers are included. Browser UI must communicate with registered devices through the narrow, authenticated local bridge or approved provider SDK. Do not let the browser send arbitrary shell commands, raw device paths or unvalidated network destinations. Keep terminal payment initiation and provider-confirmed settlement as separate states.

## Pull requests and release

Every PR must include: purpose, impacted modules, schema/API changes, permission and tenant implications, migration notes, tests run with results, provider/device sandbox evidence, rollout and rollback notes, and documentation updates. Merge only after required CI checks pass and an authorized reviewer approves. Deploy to staging first; run migrations and smoke tests; then promote to production with monitoring and rollback readiness.


## Card terminal and worker configuration

Card provider secrets are configured server-side through ONECORE_CARD_TERMINAL_PROVIDERS. The POS terminal registry stores only provider slug, branch, terminal ID, currency and active state. The current adapter contract is signed HMAC/JSON with idempotency, provider status lookup and signed callbacks; vendor-specific protocol differences require an adapter and sandbox UAT.

The OneCore AI execution worker receives only ONECORE_AI_WORKER_API_URL (HTTPS) and ONECORE_AI_WORKER_TOKEN. It polls the authenticated API tick endpoint; it has no database URL, credentials or runtime role. The API owns queue claims and sets the narrowly scoped app.ai_worker database context; the agent-jobs RLS policy otherwise requires the current organization context. The API rechecks the actor, membership, module entitlement and permissions before executing allow-listed actions. External worker mode is the default; enable embedded execution only as an explicit development choice.
