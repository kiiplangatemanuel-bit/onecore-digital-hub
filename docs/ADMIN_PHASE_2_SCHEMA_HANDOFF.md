# Administration Phase 2 — database and frontend handoff

This document records the remaining work that must be completed through OneCore's backend-owned Alembic schema and canonical frontend workflows. Do not bypass the rules in `AGENTS.md` by hand-editing generated routes or database migration directories.

## Current repository facts

- The current Alembic graph on `main` is expected to have one head, `0164_document_lifecycle_email_purpose`. Keep the existing revision history unchanged.
- `platform_integration_credentials_admin` in revision `0161_shared_integrations_branding` currently allows only active `root_superadmin` and `platform_admin` users.
- The API permission catalogue also grants `integrations.read` and `integrations.manage` to `developer_api_admin`, and persisted rows in `platform_permission_overrides` can grant or revoke individual permissions.
- The root canonical frontend is the canonical editing source. The app-side Superadmin route is divergent and the root route referenced by `src/routes/admin.index.tsx` is not present in the repository tree. Do not copy the app-side route wholesale or modify generated route trees.

## Required RLS behavior

Have the external editor/database owner implement and test the following policy behavior on PostgreSQL:

1. Preserve the existing worker-only SELECT policy for `app.integration_worker = 'true'`.
2. Replace the broad admin policy with separate SELECT and write policies, scoped to the `onecore_api` role.
3. SELECT requires effective `integrations.read`; INSERT, UPDATE and DELETE require effective `integrations.manage`.
4. Root Superadmin retains the immutable wildcard permission.
5. Platform Admin and Developer/API Admin receive their role defaults unless an explicit per-user revoke exists.
6. A per-user grant may authorize another platform role, unless a revoke for that same permission exists.
7. UPDATE must have both `USING` and `WITH CHECK`; write policies must not grant more than the corresponding API permission.
8. Confirm the actual table and role grants in the target PostgreSQL environment before applying.

The effective-permission predicate for a permission named `integrations.read` or `integrations.manage` is:

```sql
EXISTS (
  SELECT 1
  FROM public.users AS actor
  WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
    AND actor.is_active = true
    AND (
      actor.platform_role = 'root_superadmin'
      OR (
        (
          actor.platform_role IN ('platform_admin', 'developer_api_admin')
          OR EXISTS (
            SELECT 1 FROM public.platform_permission_overrides AS grant_row
            WHERE grant_row.user_id = actor.id
              AND grant_row.permission = '<PERMISSION>'
              AND grant_row.effect = 'grant'
          )
        )
        AND NOT EXISTS (
          SELECT 1 FROM public.platform_permission_overrides AS revoke_row
          WHERE revoke_row.user_id = actor.id
            AND revoke_row.permission = '<PERMISSION>'
            AND revoke_row.effect = 'revoke'
        )
      )
    )
)
```

Use the predicate with `<PERMISSION>` replaced by the literal permission for each policy. Do not deploy this SQL from the application branch; first validate it against the actual PostgreSQL schema, grants, RLS role, and worker behavior in the external editor-owned database workflow.

## Frontend work still required

- Reconcile the Superadmin notice page in the canonical root source, not by blindly copying the divergent `apps/web` file.
- Show notices as drafts after creation and expose a separate approval action only to users with `notices.publish`.
- Display author and approver identities and disable self-approval in the UI; the API remains authoritative.
- Regenerate TanStack Router files with the project's supported tooling after the canonical route is restored. Never hand-edit `routeTree.gen.ts`.
- Run the frontend unit tests and production build after source synchronization.

## Validation checklist

- [ ] Single Alembic head remains `0164_document_lifecycle_email_purpose`.
- [ ] Disposable PostgreSQL test verifies admin SELECT/write, user revoke, explicit grant, root wildcard, and worker SELECT.
- [ ] API tests verify notice draft creation, author self-approval denial, independent approval, and effective permission revocation.
- [ ] Shared platform credentials can be encrypted and decrypted using the dedicated platform Fernet key.
- [ ] Tenant credential encryption continues using its existing AES-256-GCM service and key.
- [ ] external editor root frontend and app-side synchronized frontend are reconciled without overwriting app-only work.
- [ ] Backend and frontend CI pass before merge.
- [ ] Production environment key is provisioned through the secret manager, with a tested compatibility plan for existing encrypted credentials.
- [ ] No production migration, key rotation, or deployment occurs without a separate approved rollout and rollback plan.
