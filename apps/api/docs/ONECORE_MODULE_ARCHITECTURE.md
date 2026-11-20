# OneCore module architecture

## Canonical registry

`app.core.module_registry` is the canonical tenant-module catalogue. It defines stable module keys, display names, group placement, descriptions, ordering and shared-service dependencies. `app.core.authorization.ALL_TENANT_MODULES` is derived from this registry so the permission validator and module catalogue cannot drift independently.

The organization workspace exposes `GET /api/v1/workspace/modules/catalog`. It returns grouped modules with four separate facts:

- `platform_status`: platform catalogue lifecycle state.
- `entitled`: active subscription or Superadmin entitlement.
- `organization_enabled`: organization administrator activation.
- `user_can_read`: effective role matrix plus individual membership override.

A module is available to a user only when entitlement, organization activation and the user's permission all allow it. The response explicitly declares that module activation does not grant user access.

## Organization activation

`PUT /api/v1/workspace/modules` continues to accept only modules with active entitlements. It now rejects an activation set that omits dependencies declared by the canonical registry. Dependencies are explicit; the system does not silently activate or grant permissions to other modules.

## Shared platform architecture

Industry modules reuse shared finance, billing, inventory, workflow, document and reporting capabilities through declared dependencies. Specialist modules should remain disabled or unavailable until their own domain workflows, authorization, audit, reconciliation and acceptance tests are complete. Catalogue presence is not production-readiness evidence.

## Release safety

This increment is application code only and introduces no database migration or production data change. Before production promotion:

1. Run backend unit and integration tests, including the module registry tests.
2. Verify the catalog endpoint under an organization-admin identity and verify non-admin denial.
3. Verify entitlement, organization activation and member permission independently, including a member with module entitlement but no read permission.
4. Verify dependency rejection and successful activation when all dependencies are entitled and selected.
5. Run staging PostgreSQL RLS and cross-tenant tests; retain RLS.
6. Verify existing Superadmin entitlements and organization workspace behavior.
7. Promote through the normal staging acceptance and release process.
