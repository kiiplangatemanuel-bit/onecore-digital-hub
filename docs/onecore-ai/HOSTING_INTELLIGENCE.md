# Hosting, domains and deployment intelligence

## Platform topology
- Frontend: Vercel single application deployment; `src/` is source of truth and `apps/web/` is synchronized build mirror.
- Backend: one shared FastAPI API in `apps/api/`, deployed on Render.
- Database: PostgreSQL/Supabase with Alembic-managed schema; production database remains authoritative.
- AI worker: internal API-mediated HTTP polling process in the same OneCore Render project. It has no database or provider credentials.
- Customer domains: verified hostnames alias the same frontend application and resolve to an existing tenant only through verified, active, TLS-ready domain records.

## Domain lifecycle
1. Confirm domain ownership and intended hostname (apex, www, staff subdomain).
2. Create the domain association through the authorized platform workflow.
3. Publish provider-prescribed DNS records exactly; do not invent A/AAAA/CNAME/TXT targets.
4. Verify DNS propagation and ownership TXT challenge.
5. Wait for provider certificate issuance; confirm TLS handshake and hostname match.
6. Mark domain active only after DNS and TLS checks pass.
7. Verify host-to-tenant resolution against verified active domain record and existing membership.
8. Test redirects, cookies, CORS, canonical URLs, robots/noindex and tenant isolation.
9. For failure, collect authoritative DNS answers, TTL, resolver, certificate chain and provider status before changing records.

## DNS troubleshooting
- NXDOMAIN: verify authoritative nameservers and exact record name.
- Wrong target: compare record type/name/value with Vercel/Render instructions.
- CNAME at apex: use provider-supported flattening/ALIAS/ANAME where documented; never guess.
- TXT verification: preserve exact token and avoid duplicate conflicting records.
- Propagation: inspect authoritative nameservers first, then multiple recursive resolvers; account for TTL.
- Mixed records: remove only obsolete records after identifying the active service and confirming ownership.
- DNSSEC: investigate DS/DNSKEY mismatch before disabling anything.

## SSL/TLS troubleshooting
Check hostname coverage, CAA restrictions, DNS challenge, certificate issuance state, expiry, chain, SNI and redirect loops. Do not claim SSL is active based only on a DNS record or dashboard configuration.

## Vercel frontend
Check project/repository linkage, production branch, root directory, install/build command, environment variable names, build output, deployment protection and domain assignment. Build from root frontend source and follow the repository sync workflow; do not manually edit `apps/web/` mirror.

## Render API and worker
Check service type, repository/ref, Dockerfile/context, start command, health/readiness, region, environment variable names, deploy commit and logs. API migrations must be reviewed and applied via controlled release procedure. The AI worker start command is `python -m app.workers.onecore_ai_agent_worker`; only API URL, shared worker token and non-secret process settings belong on that worker. API mode must be external when the dedicated worker owns polling.

## Release safety
- Use isolated staging backend/database, not production.
- Verify migration chain and upgrade/downgrade/re-upgrade against a disposable restored database.
- Test RLS/tenant isolation and backup restore.
- Run backend and frontend tests/builds and authenticated end-to-end smoke tests.
- Promote only the reviewed commit after evidence and explicit approval.
- Never run destructive migration, change production DNS, rotate secrets or promote deployment based solely on AI recommendation.

## Required troubleshooting evidence
Environment name, service/deployment ID (non-secret), commit SHA, timestamp/timezone, request ID, sanitized logs, DNS record answers, TLS result, health endpoint result and relevant provider status. Never collect secret values.
