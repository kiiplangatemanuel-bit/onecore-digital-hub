# Product, Module, Global Configuration and Tenant Entitlement Increment

## Added in PR #73
- Central product catalogue with stable keys, category, lifecycle status, version and metadata.
- Product modules linked to a product, with version, lifecycle state, dependency references and metadata.
- Versioned global configuration. Publishing creates a new immutable version; rollback copies a selected historical value into a new version.
- Credential/secret-like keys are rejected from global configuration values; secrets belong in the secrets manager.
- Tenant entitlement overrides with enabled state, optional numeric limits, manual/contract source, reason and optional effective dates.
- Effective entitlement resolver combines the active subscription plan with tenant override records. Tenant override takes precedence; expired/future overrides are denied; inactive tenants, inactive plans and out-of-term subscriptions are denied.
- Runtime enforcement is integrated into the shared `active_membership` dependency: every mapped business API request is checked server-side against the effective module entitlement and membership permissions, so hiding a sidebar item is not the security boundary.
- Role permission catalogue extended for products, modules, global configuration and tenant entitlements.
- PostgreSQL RLS and grants on all four new tables.
- Migration `0087_platform_catalog_entitlements` follows `0086_platform_operations`; migration `0088_seed_product_module_entitlements` seeds the real OneCore product/module catalogue and adds tenant-safe PostgreSQL read policies for entitlement evaluation.
- Backend tests cover payload validation, plan/override precedence, expired entitlements and immutable config versions.
- Superadmin frontend gains permission-filtered navigation and read views for products, modules, current global configuration and tenant entitlement lookup.

## Runtime enforcement now connected
- The shared `active_membership` dependency resolves every mapped business API path to its OneCore module and rejects direct API calls when the tenant is not entitled or the member lacks permission.
- Tenant override precedence is module override, then parent-product override, then active/trialing subscription-plan entitlement. Explicit denies, future/expired overrides, inactive plans, expired subscriptions and disabled catalogue entries fail closed.
- Product/module catalogue lifecycle is checked on every protected request. A disabled parent product blocks all its modules; disabled/draft modules are blocked even if a tenant override exists.
- Organization module activation is an additional opt-in, not a substitute for a licence. Workspace module listing, activation and access responses now use the same effective entitlement resolver.
- Superadmin entitlement writes accept only real OneCore product keys or module keys; product overrides apply to all modules under that product, while a module-specific override takes precedence.
- PostgreSQL RLS permits tenant runtime reads of catalogue lifecycle state and only the current tenant's entitlement overrides; write access remains platform-admin controlled.

## Remaining before production sign-off
- Add dependency-aware rollout/impact confirmation to product/module lifecycle write UI and finish the Superadmin create/edit/publish/history/rollback forms.
- Verify all non-membership machine-to-machine routes and signed callbacks against the same product entitlement policy, without breaking provider callbacks or developer API-key authentication.
- Test plan activation, renewal, grace periods and subscription changes end-to-end.
- PostgreSQL migration upgrade/downgrade and all affected API/frontend suites must pass on CI runners.

## Safety
The existing administrator login, MFA routes and authentication implementation are not changed by this increment. Superadmin API operations remain permission guarded; global configuration is root-only at the database RLS layer. No secrets should be stored in global configuration.


## Latest implementation increment
- Superadmin now has create/edit forms for products and modules, including lifecycle status, version, metadata and module dependencies.
- Global configuration now supports publishing new versions, browsing immutable history and rollback-as-a-new-version.
- Tenant entitlement screens now assign/edit module and product overrides with enable/deny, limits, source, start/end dates and reason.
- Product-level subscription entitlements now license the product's mapped modules; module-list and product-list plan shapes are both recognized by the runtime resolver and tenant entitlement display.
- Verified subscription payment activation checks that the plan is still active and that payment amount/currency match the subscription snapshot. Active and past-due renewals extend from the later of the existing expiry or verification time; the resolver grants access only while the resulting term is active.
- Production readiness checks now include all four platform catalogue/configuration/entitlement tables. PostgreSQL-specific catalog tests assert forced RLS and the runtime read policies.
- Regression tests cover actual OneCore API prefix-to-module classification and subscription activation/renewal/expiry behavior.
- CI reruns have been requested for the latest head; results must be checked before considering these changes verified.


## Follow-up UI and subscription verification coverage
- Superadmin `CatalogControls` exposes create/edit forms for products and modules, validates JSON metadata/dependencies before submission, and now locks product/module keys while editing because those keys are referenced by tenant contracts and API route authorization.
- Global configuration UI supports publishing a new version, reading version history and rolling back by publishing a new immutable version.
- Tenant entitlement UI supports organization lookup, effective plan/override review, product/module grant or deny, source, optional limit, validity window and audit reason.
- Backend subscription tests cover pending-payment denial, verified activation, verified renewal without shortening an unexpired term, and expiry denial. Added a product-level plan entitlement test proving a product licence grants its catalogue modules but not unrelated modules.
- Route-classification regression coverage exercises the actual API module families so direct requests resolve to a server-side module entitlement check.
- These tests are committed but not yet executed: latest backend and frontend GitHub Actions jobs still terminate before runner allocation (runner_id=0; zero steps). PostgreSQL upgrade/downgrade and RLS execution therefore remain unverified.
