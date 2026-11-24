# Superadmin implementation tracker

Source: OneCore Complete Ecosystem and Workflow Master Specification, category 26, with linked governance and operational categories.

Status is based on repository evidence, not the presence of a module folder.

| Capability | Current repository evidence | Status | Remaining acceptance |
|---|---|---|---|
| Dashboard | Protected live overview API and role-aware KPIs | Partial | Revenue/adoption/health/security alerts and role-specific widgets |
| Identity and access | 11 platform roles, backend permissions, MFA policy, Root-only overrides, audit and auth-version invalidation | Partial | Full session/device/login history and access review workflows |
| Organizations | List and activate/suspend controls; tenant entitlement resolver and audited manual/contract override APIs with effective dates and limits | Partial | Registration approval, provisioning, branch provisioning, entitlement write UI and adoption/onboarding |
| Products and modules | Product/module registry seeded from the live OneCore module catalogue; lifecycle status, version, dependencies, metadata, RLS; shared API dependency enforces module and parent-product status plus tenant/module/product overrides on mapped business routes | Partial | Non-membership machine-to-machine/callback coverage, frontend write controls and end-to-end subscription lifecycle tests |
| Subscriptions and licensing | Plans, subscriptions, payment review and validated boolean/limit entitlement schema; tenant overrides and parent-product/module licensing are enforced by the shared business API authorization boundary | Partial | Invoices, receipts, refunds, trials, renewals, grace periods and full commercial lifecycle verification |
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


## PR #294 continued administration increment

- Expanded the protected platform overview with inactive users, total modules, suspended organisations, pending owner invitations, branch totals, expired subscription terms, payment status counts, verified subscription revenue grouped by currency, product/module status counts and recent security-related audit events.
- Added open, unanswered (latest message from requester) and unassigned support ticket counts using persisted support tickets and their latest messages.
- Added organisation directory search, active/suspended and industry filters, and client pagination over up to 500 records; the backend already supports bounded organisation listing and search.
- Revenue totals are derived only from subscription payment rows with status `verified`; different currencies are never combined. The dashboard labels these as verified subscription revenue, not total company revenue.
- Added the Superadmin integrations readiness endpoint and tab. It reports provider enablement and missing configuration names for M-Pesa, eTIMS, SHA, bank, email, SMS, WhatsApp and AI. It never returns secret values and deliberately reports `connection_verified=false` because no live probe is performed.
- Added organisation billing UI backed by existing subscription plans, current subscriptions and payment history. Organisation administrators can request a plan and submit external payment references; submissions remain pending until existing authorised payment review verifies them. The workspace also supports the existing authenticated cancellation operation; active-plan upgrades remain a platform-reviewed workflow gap.
- Added organisation department directory and creation controls using the existing tenant/branch-scoped department API. Manager assignments are limited to active organisation members with eligible manager/HR roles. Added soft-deactivation restoration endpoint and inactive-department listing restricted to organisation HR administrators.
- Added organisation integration registry UI using the existing tenant-scoped platform-programme integration resource. It stores only secret-manager references, validates production certification references, and does not claim provider connectivity.
- Existing organisation branch management, invitations, membership/role assignment and profile configuration are retained.
- Added route registration and secret non-disclosure tests for integration readiness, and department restoration route coverage.

**Verification status:** IMPLEMENTED — NOT VERIFIED. No tests or builds have executed on a GitHub runner in this increment. No migration or production data write was performed. Organisation integration registry requires the existing platform-programme entitlement; external secret-manager resolution and provider probes are not implemented by this UI.


## Verification boundary
GitHub Actions runs for this branch are currently terminating before runner allocation: the reported jobs have `runner_id=0`, no runner name and zero steps. Therefore no backend tests, PostgreSQL migration upgrade, frontend lint, build or test suite has actually executed. Do not merge or deploy this increment until both CI workflows run on a real runner and pass.



## PR #294 — administration and communications increment (pending verification)

- Root Superadmin direct product and module publishing controls are connected to backend endpoints with explicit Root-role checks; publication remains distinct from organisation entitlement activation.
- Global published notices have a recipient-scoped RLS read policy. Organisation administrators can publish organisation-scoped in-app notices to all active members or a validated member subset.
- Notification read state is per recipient, with individual and bulk mark-as-read, read history, and all/read/unread filtering.
- Support Admin role access is aligned with support ticket/message/attachment RLS. Authenticated customer replies notify Root Superadmin and Support Admin; staff replies notify only the authenticated ticket creator. Audit and notice inserts are constrained to the related support ticket/message.
- Root Superadmin can edit/extend and complete maintenance windows; the public maintenance feed remains the announcement source for affected users.
- Canonical `src/` and deployed `apps/web/` administrative UI changes are both included; mirrors were updated without replacing the full independently developed frontend.
- Added Alembic revisions `0106_global_notice_recipient_read` and `0107_support_admin_rls_and_notices`, plus route-contract and PostgreSQL catalog tests.
- **Status: IMPLEMENTED — NOT VERIFIED.** Migrations have not been applied; no staging database is available in the current workspace. GitHub Actions still terminates before executing steps, and Vercel is rate-limited. Do not merge/deploy until PostgreSQL upgrade tests, backend/frontend CI, tenant isolation, support round-trip and maintenance visibility pass in isolated staging.


## Product entitlement enforcement increment
- Seeded eight OneCore products and 22 module catalogue entries through migration `0088_seed_product_module_entitlements`.
- Integrated module entitlement enforcement into `active_membership`, which is already a required dependency across mapped business API route families. Direct API calls now receive the same licence and permission checks as workspace navigation.
- Enforcement precedence: platform-disabled product/module blocks all access; module override wins over parent-product override; either override wins over plan entitlements; otherwise an active/trialing, in-term subscription and active plan must license the module.
- Tenant overrides are tenant-scoped under PostgreSQL RLS; catalogue reads needed by runtime enforcement are SELECT-only.
- Workspace module listing and activation now use the same effective entitlement resolver.
- Added backend regression tests for explicit deny, contract grant, expiry, product/module lifecycle, plan licensing and activation checks.
- CI is not yet a verification result: latest backend and frontend workflow attempts again failed before runner allocation (`runner_id=0`, no steps).

## Readiness-gated catalogue publication
- Added a Root Superadmin-only preview-and-publish endpoint for product/module catalogue entries. Preview is the default and performs no writes.
- Publication is atomic and limited to draft/development/beta modules with active-or-publishable dependencies, a valid active/draft parent product, and positive whole-number monthly and annual KES registration prices. Missing dependencies, invalid prices and non-publishable lifecycle states are reported as blocked rather than exposed to customers.
- Parent products are listed publicly only when at least one eligible module is ready. Publication writes include actor, timestamp, reason and audit events. This does not grant any organisation subscription or tenant entitlement.
- Commercial solution categories and Starter/Custom/Enterprise package records remain governed by their own persisted active status, capability mapping and effective pricing; this endpoint does not activate incomplete package pricing or bypass those controls.
- **Verification status:** implementation committed to a feature branch; CI and runtime database preview still required before execution. No production catalogue rows have been changed.
