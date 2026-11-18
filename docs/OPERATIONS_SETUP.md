# OneCore System Setup and Operations Guide

## Deployment topology

- Frontend: Vercel project connected to the canonical OneCore frontend repository/branch.
- API: one FastAPI service on Render.
- Database: PostgreSQL/Supabase with Alembic-managed schema.
- Background processing: dedicated Render worker services for email, notifications and approved AI agent execution. The Render blueprint sets `ONECORE_AI_WORKER_MODE=external` on the API and runs `python -m app.workers.onecore_ai_agent_worker` in the AI worker. The worker receives only the API HTTPS origin and a shared worker token through Render service references; it has no database credentials and performs all queue operations through authenticated API requests. Do not enable an embedded database consumer and the dedicated worker unintentionally.
- Files: private S3-compatible object storage with malware scanning configured before uploads are enabled.
- Email: verified provider sender/domain and server-side API credentials.
- Payments: sandbox credentials first; live credentials only after provider approval, callback verification and UAT.

The canonical public application is one domain with path-based experiences. Do not reintroduce separate role-specific portals or frontend deployments.

## Environment configuration

Configure secrets in the hosting provider's environment manager, not source control. Typical settings include:

- API: database URL, signing/encryption keys, allowed CORS origins, public application origin, trusted proxy configuration and environment name.
- Frontend: the public API origin and public, non-secret feature settings only.
- Workers: use only the service-specific credentials they require. The OneCore AI execution worker receives the API HTTPS origin and worker authentication token only; it must never receive database URLs, credentials or runtime roles.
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


## Card-terminal provider configuration

Set \`ONECORE_CARD_TERMINAL_PROVIDERS\` in the Render API environment manager. Use a JSON object keyed by a short provider slug; each entry must include an HTTPS \`base_url\`, exact \`allowed_hosts\` list, \`api_key\`, \`api_secret\`, and \`merchant_id\`. Optional paths may override the documented OneCore HMAC/JSON adapter defaults. Keep the JSON value in the secret manager; never add it to frontend variables or source control. A sample shape (with placeholders only):

\`\`\`json
{
  "provider_slug": {
    "base_url": "https://gateway.example",
    "allowed_hosts": ["gateway.example"],
    "api_key": "SET_IN_RENDER_SECRET_MANAGER",
    "api_secret": "SET_IN_RENDER_SECRET_MANAGER",
    "merchant_id": "MERCHANT_ID"
  }
}
\`\`\`

Configure the branch terminal through the authenticated POS workspace. The provider must implement the documented HMAC request and signed webhook contract or be integrated through a dedicated vendor adapter. Do not enable live card processing until the selected acquirer has supplied its terminal API specification, sandbox merchant credentials, webhook signing procedure and physical terminal UAT evidence.


## OneCore AI approved-action worker

The API lifespan starts the durable approved-agent worker loop. Set \`ONECORE_AI_WORKER_TOKEN\` to a high-entropy secret in the Render API environment. Without it the worker deliberately remains disabled and logs a warning. The worker claims one approved job at a time using PostgreSQL row locking with \`SKIP LOCKED\`, rechecks the approving administrator, organization, AI feature, module entitlement and current module permission, executes only allow-listed operations, and performs read-after-write verification before marking a job complete. The internal tick route is protected by the same token and returns 404 when unauthorized.

Monitor queued, failed and stale jobs through Superadmin AI overview. Do not set the token in frontend variables or commit it to source control. The worker is enabled only after the secret is configured and the API service is restarted/redeployed.


## OneCore AI worker secret

Set ONECORE_AI_WORKER_TOKEN as a high-entropy server-side secret in Render only. The API lifespan worker loop and internal agent-worker tick endpoint remain disabled when this variable is absent. Do not expose it to the frontend, logs, GitHub Actions artifacts or organization administrators. Rotate it after suspected disclosure and restart the API service so the worker reloads the new value.

## Card terminal provider environment example

Set ONECORE_CARD_TERMINAL_PROVIDERS in Render's secret environment manager. The value is JSON keyed by a provider slug. Example shape only; replace the host, paths, merchant and credentials with the acquirer's official sandbox contract:

{
  "acquirer-sandbox": {
    "base_url": "https://sandbox.gateway.example",
    "allowed_hosts": ["sandbox.gateway.example"],
    "api_key": "SET_IN_RENDER_SECRET_MANAGER",
    "api_secret": "SET_IN_RENDER_SECRET_MANAGER",
    "merchant_id": "SANDBOX_MERCHANT_ID",
    "paths": {
      "authorize": "/v1/transactions",
      "status": "/v1/transactions/{transaction_id}",
      "cancel": "/v1/transactions/{transaction_id}/cancel"
    }
  }
}

The generic adapter signs method, relative path, timestamp and canonical JSON body. A real acquirer may use OAuth, mTLS, a vendor SDK, terminal push protocols or a different signature format; implement a provider-specific adapter instead of forcing an incompatible provider into this example. Never put the JSON or credentials in source control or a VITE_ browser variable. Configure the provider before creating a branch terminal record in the POS module.
