# Organisation white-label branding and custom domains

## Architecture

White-label websites are part of the existing OneCore multi-tenant application.
A custom hostname is an alias to one existing organisation, not a separate
deployment, database, authentication store, or account system. The existing
organisation membership, roles, permission overrides, branch scope, modules,
subscription and records remain authoritative.

Every public, login and authenticated workspace footer must retain:

**Powered by OneCore**

Organisation branding cannot hide, replace or edit that attribution.

## Superadmin entitlements

Root Superadmin opens **Organisation White-Label & Domains** from the platform
administration workspace. The API is independently restricted to the existing
Root Superadmin role and MFA-protected session.

Two independent feature entitlements are supported in subscription plans and
Superadmin grants:

- `white-label-branding`: logo, favicon, organisation name, colours, typography,
  contact details, SEO metadata and public website publishing.
- `custom-domain`: organisation-owned hostnames for the public site and staff
  sign-in.

Superadmin grants or suspends these features per organisation with a reason.
The update is audited. Disabling branding unpublishes the public site while
preserving its saved settings. Disabling custom domains suspends active domain
mappings. Re-enabling restores only domains that had already passed verification
and HTTPS activation.

## Organisation setup

The organisation administrator opens **Website & Digital Presence** and uses
the guided branding form. The settings are stored as tenant-scoped website
records. The administrator can request a hostname and add the returned TXT
ownership challenge at the domain registrar.

After TXT verification, the domain remains in `verified` / `pending_vercel`
state. It is deliberately not treated as live yet.

## Hosting and TLS activation

The hostname must be added to the existing OneCore production Vercel project.
The domain owner must configure the exact A or CNAME record shown by Vercel for
that project. Do not copy generic DNS targets or overwrite existing MX/email
records. Vercel provisions HTTPS after DNS is correctly configured.

Root Superadmin then uses the activation queue to check the hostname's TLS
certificate. Only a verified domain with a valid HTTPS certificate becomes
`active` / `active`. The tenant host resolver accepts only that state.

The current flow intentionally does not pretend that a TXT verification alone
provisions TLS or attaches a hostname to Vercel. Project attachment and DNS
configuration remain explicit deployment steps until a Vercel domain-management
credential and project ID are configured for an automated integration.

## Login and tenant resolution

The custom-domain login screen loads a public, non-sensitive brand profile.
After authentication, the API resolves the request Origin to the active verified
domain and checks that the signed-in user has an active membership in the mapped
organisation. The browser selects that existing organisation before entering
the workspace.

The API host resolver independently pins authenticated requests to the
organisation mapped by the verified custom hostname. It rejects a conflicting
organisation header and rechecks the effective custom-domain entitlement. All
existing role, permission, branch, subscription and row-level security checks
continue to apply.

Public host resolution never returns an organisation ID, user list, roles,
subscription details, or private records. Unknown, unverified, inactive or
non-TLS hosts are not accepted as tenant hosts.

## Branded customer experience

The public resolver `GET /api/v1/website/resolve-host?host=...` returns only the safe brand allow-list required by the login experience: organisation display name, logo, favicon and brand colours. It never returns tenant identifiers, user lists, roles or subscription data.

The shared authentication shell and workspace header consume this public brand profile on customer-owned domains. They apply the organisation's logo/name, primary and accent colours and favicon. Customer domains do not show OneCore marketing navigation, platform-branded AI assistant or OneCore logos in the header. The authenticated workspace separately calls `/website/host-context`; the backend confirms the Origin maps to an active HTTPS-ready domain and that the signed-in user has an active membership in that organisation before the frontend loads tenant-scoped workspace data.

A customer-owned domain is restricted to the tenant website, sign-in and recovery, invitations, account/security, support, files and authenticated workspace routes. OneCore public marketing, developer marketing and platform administration routes remain on the canonical OneCore host.

All customer-facing website, authentication and workspace footers use the small fixed attribution **Powered by OneCore**. Organisation branding cannot replace or hide it.

## API surface

- `GET /api/v1/website/resolve-host?host=...` — safe public login branding.
- `GET /api/v1/website/host-context` — authenticated organisation resolution.
- `GET /api/v1/website/admin` — tenant branding, page list, domain list and entitlement state.
- `GET/PUT /api/v1/website/settings` — tenant branding settings.
- `GET/POST /api/v1/website/domains` — domain request/list.
- `GET/POST /api/v1/website/pages` — list/create tenant website pages.
- `PUT/DELETE /api/v1/website/pages/{id}` — update/remove a tenant website page.
- `POST /api/v1/website/domains/{id}/verify` — TXT ownership verification.
- `POST /api/v1/website/domains/{id}/primary` — select active HTTPS primary.
- `GET /api/v1/admin/white-label/organizations` — Root Superadmin overview.
- `PUT /api/v1/admin/white-label/organizations/{id}` — audited feature grants.
- `GET /api/v1/admin/white-label/domains` — activation queue.
- `POST /api/v1/admin/white-label/domains/{id}/activate` — HTTPS-checked activation.

No database migration is required: this increment uses the existing
`custom_domains`, `tenant_entitlements`, `records`, subscriptions and audit
tables.
