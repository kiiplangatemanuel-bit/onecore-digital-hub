# Superadmin Control Centre

Master specification category: **26**

## Implemented foundations
- Privileged platform dashboard with live database counts and role-aware financial metrics.
- Separate platform administrator roles, mandatory MFA policy, permission catalogue and backend permission guards.
- Root-only role assignment and individual permission overrides, with audit reasons and session invalidation.
- Organization listing and status controls; user listing and status controls.
- Subscription plans, subscription monitoring and payment verification/rejection workflows.
- Platform notices with a separate publisher approval flow.
- Platform audit history.
- Scoped feature flags with deterministic rollout evaluation, country/plan conditions, expiry, audit and PostgreSQL RLS.
- Maintenance window records with independent approval for restrictive modes.
- Incident registration, severity, timeline, ownership fields and status progression.

## Remaining implementation scope
The Superadmin module is **not complete**. Remaining work includes:
- Product/module catalogue, module dependencies, tenant entitlements and controlled registration visibility.
- Global settings, configuration versioning and rollback.
- Integration/provider registry, credential references/rotation, API/SHA/eTIMS health and reconciliation.
- Full CMS, multilingual content, media, SEO, careers, partner, developer and support administration.
- Security/privacy centre, suspicious activity workflows, access reviews, data requests and breach response.
- Service directory, public status centre, releases, staged deployments and rollback evidence.
- Backup inventory, restore verification, PITR and disaster-recovery exercises.
- Maintenance execution controller, health checks, service restrictions and automatic reopening.
- Incident escalation, external communications, post-incident reviews and status-page integration.
- Tenant onboarding/provisioning, analytics, reports, domains and global branding controls.
- End-to-end UAT, production monitoring, operational runbooks and verified restore evidence.

## Production rule
A visible tab, database record or API endpoint is not proof that a capability is production-ready. Each item requires schema/migration, backend authorization, frontend workflow, validation, audit, automated tests, monitoring, documentation, deployment and UAT evidence. Superadmin must not receive unrestricted access to confidential tenant content.
