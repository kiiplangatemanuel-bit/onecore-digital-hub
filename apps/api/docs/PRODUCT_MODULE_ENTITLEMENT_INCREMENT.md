# Product, Module, Global Configuration and Tenant Entitlement Increment

## Added in PR #73
- Central product catalogue with stable keys, category, lifecycle status, version and metadata.
- Product modules linked to a product, with version, lifecycle state, dependency references and metadata.
- Versioned global configuration. Publishing creates a new immutable version; rollback copies a selected historical value into a new version.
- Credential/secret-like keys are rejected from global configuration values; secrets belong in the secrets manager.
- Tenant entitlement overrides with enabled state, optional numeric limits, manual/contract source, reason and optional effective dates.
- Effective entitlement resolver combines the active subscription plan with tenant override records. Tenant override takes precedence; expired/future overrides are denied; inactive tenants, inactive plans and out-of-term subscriptions are denied.
- Reusable FastAPI `require_tenant_entitlement(key)` dependency for business endpoints that include a verified `organization_id` or `org_id` path parameter.
- Role permission catalogue extended for products, modules, global configuration and tenant entitlements.
- PostgreSQL RLS and grants on all four new tables.
- Migration `0087_platform_catalog_entitlements` follows `0086_platform_operations`.
- Backend tests cover payload validation, plan/override precedence, expired entitlements and immutable config versions.
- Superadmin frontend gains permission-filtered navigation and read views for products, modules, current global configuration and tenant entitlement lookup.

## Required integration before claiming complete enforcement
- Product/module lifecycle mutations need dependency-aware disable/deprecation checks and controlled rollout integration.
- Each product business API must adopt `require_tenant_entitlement` using its trusted tenant route context; the new resolver alone does not automatically gate all existing product APIs.
- UI write forms for product/module creation, configuration version publishing/rollback and tenant override management need to be completed.
- Full module assignment from a plan and subscription activation/renewal must be tested end-to-end.
- PostgreSQL migration upgrade/downgrade and all affected API/frontend suites must pass on CI runners.

## Safety
The existing administrator login, MFA routes and authentication implementation are not changed by this increment. Superadmin API operations remain permission guarded; global configuration is root-only at the database RLS layer. No secrets should be stored in global configuration.
