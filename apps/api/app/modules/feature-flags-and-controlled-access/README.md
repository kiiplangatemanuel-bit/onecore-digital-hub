# Feature Flags and Controlled Access

Master specification category: **66**

## Implemented in the Superadmin increment
- Durable global, product, module, tenant, user and developer flag scopes.
- Root Superadmin, Platform Admin and Release Manager authorization through platform permissions.
- Controlled rollout from 0 to 100 percent with deterministic subject hashing.
- More-specific scopes override broader scopes, including explicit disable overrides.
- Optional country and subscription-plan conditions.
- Optional start and expiry timestamps.
- Audited create/update operations with a mandatory reason.
- PostgreSQL constraints, indexes and row-level security.
- Superadmin UI for listing, creating, enabling and emergency disabling flags.

## Remaining scope
Percentage rollout and country/plan conditions are implemented in the evaluator, but the calling product services must still integrate the evaluator before a flag can control a particular customer-facing capability. Developer beta workflows, richer audience analytics, approval policies for high-risk flags and end-to-end product rollout evidence remain outstanding.

## Production acceptance
- Apply Alembic migration `0085_platform_feature_flags`.
- Run backend unit and PostgreSQL RLS tests.
- Integrate `is_feature_enabled` at each product/module enforcement point.
- Verify tenant/user precedence, expiry, rollback and stable rollout behavior.
- Confirm the production database runtime role has the required table grants.
