# OneCore Digital Hub integration

## Runtime connection

Set `VITE_ONECORE_API_URL` in the Vercel frontend deployment environment to the HTTPS origin of the existing OneCore FastAPI deployment. Do not include `/api/v1` in the value. Example format: `https://api.example.com`.

The frontend calls the existing service:
- `/api/v1/auth/login` using OAuth2 form encoding (the FastAPI endpoint expects `username` and `password`).
- `/api/v1/auth/register-organization` using the backend's organization registration schema.
- `/api/v1/auth/verify-email` and password reset request/confirmation endpoints.
- `/api/v1/auth/mfa/challenge`, `/api/v1/auth/mfa/enroll`, and `/api/v1/auth/mfa/confirm`.
- `/api/v1/auth/me` and `/api/v1/organizations` for the authenticated workspace.
- `/api/v1/support/public/tickets` for guest support requests.
- `/health` and `/ready` for the public status page's API and database-readiness indicators.

## Authentication

The existing API returns bearer access tokens. The frontend keeps the access token in tab-scoped `sessionStorage` and attaches it as an Authorization header to authenticated API requests. The backend remains authoritative for account status, MFA, roles, organization membership, tenant boundaries, and permissions. A frontend route guard is not a security boundary.

Privileged accounts are required by the backend to complete MFA enrollment. Users with an active MFA factor must complete the challenge before the app grants a normal session.

## Support

Guest support requests are stored by the backend and return a ticket number plus a guest access token. The access token must be treated as a secret and sent only in the `X-Support-Access-Token` header when reading or replying to that guest ticket.

## Deployment checklist

1. Set `VITE_ONECORE_API_URL` to the HTTPS origin of the deployed FastAPI service in the Vercel project environment.
2. Add the frontend preview and production origins to the backend's `CORS_ORIGINS` configuration.
3. Ensure the API is deployed with HTTPS and the required email delivery configuration for registration and password resets.
4. Verify `/health` and `/ready` from the browser origin.
5. Test registration, email verification, sign-in, MFA challenge/enrollment, workspace membership loading, and guest support submission.
6. Never put PostgreSQL URLs, Supabase service-role keys, JWT signing secrets, or M-Pesa/eTIMS/SHA credentials in `VITE_*` variables.

## Current scope and honest status

The workspace currently provides authenticated identity and organization membership, plus a support-centre entry point. It does not yet implement every customer product module (billing, invoices, files, reports, user invitations, finance, HR/payroll, CRM, inventory, POS, education, healthcare, SACCO, or procurement) as complete dashboard screens. Those modules must be connected individually to their existing backend endpoints and tenant/branch permission model. No demonstration data is used to imply those modules are live.

The public status page reports API health and database/security readiness. It is not yet a historical uptime/incident dashboard; that requires a public monitoring/status API.
