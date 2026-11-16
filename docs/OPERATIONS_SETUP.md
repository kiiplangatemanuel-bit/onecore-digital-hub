# OneCore System Setup and Operations Guide

## Deployment topology

- Frontend: Vercel project connected to the canonical OneCore frontend repository/branch.
- API: one FastAPI service on Render.
- Database: PostgreSQL/Supabase with Alembic-managed schema.
- Background processing: dedicated Render worker services for email, notifications, scheduled jobs or approved agent execution as required.
- Files: private S3-compatible object storage with malware scanning configured before uploads are enabled.
- Email: verified provider sender/domain and server-side API credentials.
- Payments: sandbox credentials first; live credentials only after provider approval, callback verification and UAT.

The canonical public application is one domain with path-based experiences. Do not reintroduce separate role-specific portals or frontend deployments.

## Environment configuration

Configure secrets in the hosting provider's environment manager, not source control. Typical settings include:

- API: database URL, signing/encryption keys, allowed CORS origins, public application origin, trusted proxy configuration and environment name.
- Frontend: the public API origin and public, non-secret feature settings only.
- Workers: restricted database URL/role where applicable, queue configuration, worker authentication token and provider credentials.
- Email: API key, verified sender, callback/webhook secret and public application URL.
- Payments: provider base URL, merchant identifiers, callback URL, consumer credentials and webhook verification secret.
- Storage: endpoint, bucket, access key, secret key, encryption and malware scanner configuration.

Use the exact variable names in the relevant service code and deployment blueprint. Do not invent or expose credentials in this guide. Never place secret values in `VITE_*` variables or browser bundles. Rotate credentials after suspected exposure.

## First-time deployment checklist

1. Confirm repository, production branch, build command, root directory and Node/Python versions.
2. Confirm the frontend is built from `src/` and the synchronized deployment copy is generated as intended.
3. Configure Render API and worker services from the reviewed blueprint; verify the deployed branch and start commands.
4. Provision a production database and a separate staging/test database.
5. Take and verify a pre-migration backup.
6. Apply Alembic migrations once using the designated migration process; record the resulting head revision.
7. Verify forced RLS, tenant/branch policies, least-privilege service roles and required indexes.
8. Configure CORS for exact trusted origins and verify HTTPS, cookies, proxy headers and health checks.
9. Configure email, object storage, malware scanning and payment sandbox integrations.
10. Deploy API and workers; verify `/health`, `/ready`, worker heartbeat and queue processing.
11. Deploy the frontend; verify login, organization selection, navigation and live API calls.
12. Run smoke tests with two separate test organizations and at least two roles per organization.
13. Verify logs, alerts, backups, restore procedure and rollback instructions.
14. Promote to production only after signed release approval and documented UAT.

## Operational monitoring

Monitor frontend build status, API health/readiness, database connection pool, migration head, worker heartbeat, queue age/retries/dead letters, email delivery, payment callback failures, device leases, failed peripheral commands, audit events, storage capacity and backup age. Alerts must not include secrets or sensitive payroll/health data.

## Backups and recovery

Use encrypted off-site backups with documented retention. Regularly restore into an isolated environment and verify row counts, constraints, RLS, attachments and application startup. Record recovery point objective (RPO), recovery time objective (RTO), restore owner and evidence. A local-only backup is not a verified disaster-recovery plan.

## Safe release and rollback

Do not run schema-destructive migrations during an unreviewed release. Use expand/contract migrations for schema changes that need old and new application versions to coexist. Keep the previous known-good deployment available. Roll back application code when compatible; use a forward-fix migration rather than deleting production data. Record incident timeline, impact, remediation and post-incident tests.

## Production blockers to explicitly clear

- CI runner availability and successful frontend/backend test execution.
- Vercel deployment quota/authorization and a deployment built from the intended commit.
- Render service branch, worker availability, environment variables and health.
- Migration and RLS verification against a current backup.
- Verified email sender and delivery to intended external recipients.
- Payment sandbox UAT and separate approval before live processing.
- Physical printer and payment-terminal acceptance tests on each supported model.
- Tenant/branch negative authorization tests and restore drill.

A configured variable, green-looking dashboard, successful build or mocked integration alone is not production acceptance.
