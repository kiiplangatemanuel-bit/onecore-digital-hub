# Infrastructure and deployment

This repository contains the frontend deployment configuration. The repository-root Vite/TanStack Start build is the canonical frontend source; `apps/web/` is its Vercel deployment mirror.

Deployment expectations:
- Build using the root package scripts and committed lockfile.
- Configure `VITE_ONECORE_API_URL` as a deployment environment variable.
- Keep credentials and private keys in the hosting provider's secret store; never use `VITE_*` for secrets.
- Configure SPA/server route handling for direct navigation and refreshes on internal routes.
- Exclude private workspace and Superadmin pages from public indexing.
- Run build, route, API-connectivity and smoke checks before promotion.

The backend and database are deployed independently through their existing infrastructure. This directory does not provision replacement production services.
