# Superadmin implementation tracker

Source: OneCore Complete Ecosystem and Workflow Master Specification, category 26, with linked governance and operational categories.

Status is based on repository evidence, not the presence of a module folder.

| Capability | Current repository evidence | Status | Remaining acceptance |
|---|---|---|---|
| Dashboard | Protected live overview API and role-aware KPIs | Partial | Revenue/adoption/health/security alerts and role-specific widgets |
| Identity and access | 11 platform roles, backend permissions, MFA policy, Root-only overrides, audit and auth-version invalidation | Partial | Full session/device/login history and access review workflows |
| Organizations | List and activate/suspend controls; tenant entitlement resolver and audited manual/contract override APIs with effective dates and limits | Partial | Registration approval, provisioning, branch provisioning, entitlement write UI and adoption/onboarding |
| Products and modules | Product and module registry APIs/models, lifecycle status, version, dependencies, metadata, RLS and permission-filtered UI read views | Partial | Dependency-aware lifecycle controls, plan assignment UI and adoption enforcement across business APIs |
| Subscriptions and licensing | Plans, subscriptions, payment review and validated boolean/limit entitlement schema | Partial | Invoices, receipts, refunds, trials, renewals, grace periods, licensing and commercial exceptions |
| Global settings | Root-only versioned configuration API, immutable version history and rollback-as-new-version, secret-key rejection and UI read view | Partial | Typed setting schemas, frontend publish/history/rollback controls and staged approval |
| Feature flags | Scoped records, evaluator, rollout, conditions, audit and UI | Partial | Integrate evaluator into every product/module gate; analytics and approval controls |
| Integrations and APIs | Existing provider-specific connectors elsewhere in platform | Partial | Central registry, credential references/rotation, health, retries, callback and reconciliation console |
| Security and privacy | MFA and RBAC foundations | Partial | Suspicious activity, device/session review, privacy requests, retention, breach and evidence workflows |
| CMS and digital ecosystem | Existing notice workflows; CMS module documentation | Partial | Full pages/news/media/translations/SEO/careers/partners/developers/support administration |
| Analytics and reporting | Basic platform counts and audit listing | Partial | Product adoption, API/tenant/campaign analytics, exports and scheduled reports |
| Audit | Platform audit list and administrative event writes | Partial | Tamper-evident retention, before/after records, exports and access-controlled evidence |
| Maintenance | Durable windows, scope, scheduling, approval and cancellation | Partial | Runtime execution, notices, health checks, rollback and verified reopening |
| Incidents | SEV-1–SEV-4 records, timeline, ownership fields and status transitions | Partial | Alert ingestion, escalation, communications, RCA review and status-page integration |
| Status centre | No complete public status API/dashboard found | Not implemented | Service probes, incidents, subscriptions, RSS/API and uptime history |
| Releases | Role permission foundations only | Not implemented | Release records, CI evidence, staged rollout, approval, rollback and deprecation |
| Service directory | No operational registry found | Not implemented | Service ownership, dependencies, endpoints, versions, health and lifecycle |
| Backup and DR | Existing backup scripts/runbook | Partial | Admin control surface, restore tests, PITR, RTO/RPO and disaster-recovery exercises |
| Onboarding | Tenant foundations exist | Partial | Verification, provisioning, imports, setup checklists, training and go-live evidence |
| Domains and branding | Domain-related tenant foundations and global attribution specification | Partial | Admin verification, TLS lifecycle, host mapping, attribution enforcement and audit |
| Emergency controls | Incident and maintenance records only | Partial | Scoped enforcement, dual approval, emergency disable, session revocation and rollback |

## Implemented in this increment
- Scoped feature flag persistence and deterministic evaluation.
- Root/Platform Admin/Release Manager feature flag authorization with PostgreSQL RLS.
- Maintenance window records and independent approval for restrictive modes.
- Incident records, severity and lifecycle tracking.
- Responsive Superadmin tabs for feature flags, maintenance and incidents.
- Tests added for role permissions, payload validation, rollout precedence, constraints and RLS policy presence.

## Verification boundary
GitHub Actions runs for this branch are currently terminating before runner allocation: the reported jobs have `runner_id=0`, no runner name and zero steps. Therefore no backend tests, PostgreSQL migration upgrade, frontend lint, build or test suite has actually executed. Do not merge or deploy this increment until both CI workflows run on a real runner and pass.
