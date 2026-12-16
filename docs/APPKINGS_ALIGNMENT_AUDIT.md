# OneCore / AppKings alignment and delivery audit

**Reference archive:** `Appkings.zip`  
**OneCore source archives:** `onecore-digital-hub-updated.zip`, `onecore-solutions-appkings-upgrade.zip`  
**Working branch:** `feat/university-management-system-completion`

## Reference review

The AppKings website was reviewed for information architecture and presentation patterns, not copied as source code or visual assets. Its useful patterns are:

- A clear company proposition and company profile.
- Separate product and service discovery paths.
- Sector-specific solution entry points and detailed solution pages.
- Product catalogue pages with capability descriptions.
- Client, awards, FAQ, articles and enquiry sections that can be managed as real content.
- Prominent contact, quote and onboarding calls to action.

## OneCore changes in this increment

- Reposition the public company identity as **OneCore Solutions Ltd**.
- Expand the homepage with four direct industry entry points: universities/education, healthcare, SACCO/microfinance and enterprise.
- Put the University Management System forward as the flagship higher-education implementation and identify the student, lecturer, registry and finance experiences.
- Add a tenant-branding proposition covering organisation identity, custom domains, role access and enabled modules.
- Group the catalogue into industry solutions, business operations and technology services; add live client-side search across product names, summaries and capabilities.
- Keep detailed product pages and business-need solution pages connected to the central catalogue.
- Preserve the existing organisation registration and Root Superadmin provisioning API rather than creating a second onboarding database.
- Add tenant-admin brand settings, website page authoring/publishing, domain requests, TXT verification and primary-domain controls.
- Apply tenant branding to custom-domain authentication and shared workspace headers, including logo, organisation name, primary/accent colours and favicon.
- Restrict customer-owned domains to their own public website, authentication, account, support and workspace routes. OneCore marketing, platform administration and developer marketing routes are not exposed on customer domains.
- Standardise customer-facing footer attribution to the small exact text **Powered by OneCore**.

## Existing OneCore platform capabilities retained

- One canonical OneCore host, shared frontend deployment, FastAPI API, database, identity, session and MFA.
- Tenant and branch isolation, existing role/permission and module-entitlement model.
- Root Superadmin-only organisation provisioning with reason and audit record; optional initial branch and single-use owner invitation.
- Tenant website settings, branding entitlement, custom-domain TXT verification and HTTPS/TLS activation queue.
- Existing education academic and finance foundations, plus the examination registration, eligibility, assessment, moderation and results-publication increment on this branch.
- Existing healthcare and SACCO foundations and the wider CRM, finance, HR, procurement, inventory, POS, documents, reporting and integration modules.

## Important production boundaries

- A verified TXT record is not proof that a custom domain is live. The hostname must be attached to the existing hosting project, DNS must point to that project and HTTPS/TLS must be valid before the tenant resolver accepts it. Automatic Vercel attachment still needs an approved Vercel project integration and credentials.
- Tenant public websites require the organisation's own published content and active white-label/custom-domain entitlements.
- The University Management System is the first priority, but it is not yet certified as a complete production UMS. Student-services cases, departmental clearance, transcript policy, graduation, full role-specific portal acceptance and institution-specific grading/supplementary-exam rules remain acceptance work.
- Healthcare and SACCO descriptions must not be interpreted as proof that every clinical governance, lending, dividend, group-governance, reconciliation or regulatory workflow is production complete.
- The frontend root `src/` is canonical; `apps/web/` is the Vercel mirror. This branch's GitHub Actions runner has failed before executing steps, so the mirror sync and frontend deployment build remain unverified.
- No production migration, DNS change, payment, domain activation or deployment was performed by this code change.

## Verification gates

Before merging or enabling customer production domains:

1. Run frontend lint, type-check, route tests and production build.
2. Run API tests, Alembic upgrade/downgrade and PostgreSQL RLS tests.
3. Test two or more organisations and multiple branch scopes, including a user who belongs to one tenant but attempts to access another tenant's domain.
4. Test custom-domain branding on public home, login, password recovery, invitations, workspace header, mobile navigation, favicon, colours and footer.
5. Verify customer-domain route isolation and ensure platform administration remains available only on the canonical OneCore host.
6. Complete university student, lecturer, registry and finance portal UAT before claiming the flagship UMS is complete.
