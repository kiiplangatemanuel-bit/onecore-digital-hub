# Legal-document RLS rollout handoff

**Status:** prepared for the database owner; not applied to production.

## Live database facts verified

- Project: `ckkbptqtswwoisxgijwo`, PostgreSQL 17.12.
- Runtime role: `onecore_api`; it is neither superuser nor `BYPASSRLS`, and it does not inherit other roles.
- `portal_workflow_records` and `platform_global_configs` both have RLS and FORCE ROW LEVEL SECURITY enabled.
- `onecore_api` already has SELECT, INSERT, UPDATE and DELETE table grants on both tables.
- Existing `portal_workflow_records` policies omit the `legal` portal for private record INSERT/UPDATE and do not provide shared CEO/Root access to private legal documents.
- Existing `platform_global_configs_admin_access` is Root-Superadmin-only. Public config read policies remain separate and must not be changed.
- `platform_permission_overrides` lets an actor read their own overrides and lets Root Superadmin read all overrides. The `users` table has the backend-only policy for `onecore_api`.
- No current `legal_company_ceo_signature` config row exists.

## Proposed additive policies

These policies are deliberately scoped to `onecore_api`. They do not replace or broaden the existing worker, public-read, or tenant policies. Effective access matches the application permission catalogue: Root Superadmin has immutable wildcard access; CEO has the default `legal_documents.manage` permission; another role can receive it by an explicit grant; a per-user revoke denies the permission.

Have the database owner review the SQL against the live policy definitions and test it in the approved database-owner workflow before production application.

```sql
CREATE POLICY legal_document_editor_select
ON public.portal_workflow_records
FOR SELECT
TO onecore_api
USING (
  portal_key = 'legal'
  AND record_type = 'document_version'
  AND organization_id IS NULL
  AND visibility IN ('private', 'public')
  AND EXISTS (
    SELECT 1
    FROM public.users AS actor
    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
      AND actor.is_active IS TRUE
      AND (
        actor.platform_role = 'root_superadmin'
        OR (
          NOT EXISTS (
            SELECT 1
            FROM public.platform_permission_overrides AS revoked
            WHERE revoked.user_id = actor.id
              AND revoked.permission = 'legal_documents.manage'
              AND revoked.effect = 'revoke'
          )
          AND (
            actor.platform_role = 'ceo'
            OR EXISTS (
              SELECT 1
              FROM public.platform_permission_overrides AS granted
              WHERE granted.user_id = actor.id
                AND granted.permission = 'legal_documents.manage'
                AND granted.effect = 'grant'
            )
          )
        )
      )
  )
);

CREATE POLICY legal_document_editor_insert
ON public.portal_workflow_records
FOR INSERT
TO onecore_api
WITH CHECK (
  portal_key = 'legal'
  AND record_type = 'document_version'
  AND organization_id IS NULL
  AND visibility = 'private'
  AND status = 'draft'
  AND owner_user_id = NULLIF(current_setting('app.user_id', true), '')::integer
  AND EXISTS (
    SELECT 1
    FROM public.users AS actor
    WHERE actor.id = owner_user_id
      AND actor.is_active IS TRUE
      AND (
        actor.platform_role = 'root_superadmin'
        OR (
          NOT EXISTS (
            SELECT 1
            FROM public.platform_permission_overrides AS revoked
            WHERE revoked.user_id = actor.id
              AND revoked.permission = 'legal_documents.manage'
              AND revoked.effect = 'revoke'
          )
          AND (
            actor.platform_role = 'ceo'
            OR EXISTS (
              SELECT 1
              FROM public.platform_permission_overrides AS granted
              WHERE granted.user_id = actor.id
                AND granted.permission = 'legal_documents.manage'
                AND granted.effect = 'grant'
            )
          )
        )
      )
  )
);

CREATE POLICY legal_document_editor_update
ON public.portal_workflow_records
FOR UPDATE
TO onecore_api
USING (
  portal_key = 'legal'
  AND record_type = 'document_version'
  AND organization_id IS NULL
  AND visibility IN ('private', 'public')
  AND EXISTS (
    SELECT 1
    FROM public.users AS actor
    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
      AND actor.is_active IS TRUE
      AND (
        actor.platform_role = 'root_superadmin'
        OR (
          NOT EXISTS (
            SELECT 1
            FROM public.platform_permission_overrides AS revoked
            WHERE revoked.user_id = actor.id
              AND revoked.permission = 'legal_documents.manage'
              AND revoked.effect = 'revoke'
          )
          AND (
            actor.platform_role = 'ceo'
            OR EXISTS (
              SELECT 1
              FROM public.platform_permission_overrides AS granted
              WHERE granted.user_id = actor.id
                AND granted.permission = 'legal_documents.manage'
                AND granted.effect = 'grant'
            )
          )
        )
      )
  )
)
WITH CHECK (
  portal_key = 'legal'
  AND record_type = 'document_version'
  AND organization_id IS NULL
  AND visibility IN ('private', 'public')
  AND EXISTS (
    SELECT 1
    FROM public.users AS actor
    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
      AND actor.is_active IS TRUE
      AND (
        actor.platform_role = 'root_superadmin'
        OR (
          NOT EXISTS (
            SELECT 1
            FROM public.platform_permission_overrides AS revoked
            WHERE revoked.user_id = actor.id
              AND revoked.permission = 'legal_documents.manage'
              AND revoked.effect = 'revoke'
          )
          AND (
            actor.platform_role = 'ceo'
            OR EXISTS (
              SELECT 1
              FROM public.platform_permission_overrides AS granted
              WHERE granted.user_id = actor.id
                AND granted.permission = 'legal_documents.manage'
                AND granted.effect = 'grant'
            )
          )
        )
      )
  )
);

CREATE POLICY legal_document_ceo_config_read
ON public.platform_global_configs
FOR SELECT
TO onecore_api
USING (
  config_key IN ('legal_company_ceo_signature', 'onecore_public_contact')
  AND is_current IS TRUE
  AND EXISTS (
    SELECT 1
    FROM public.users AS actor
    WHERE actor.id = NULLIF(current_setting('app.user_id', true), '')::integer
      AND actor.is_active IS TRUE
      AND actor.platform_role = 'ceo'
      AND NOT EXISTS (
        SELECT 1
        FROM public.platform_permission_overrides AS revoked
        WHERE revoked.user_id = actor.id
          AND revoked.permission = 'legal_documents.manage'
          AND revoked.effect = 'revoke'
      )
      AND (
        NOT EXISTS (
          SELECT 1
          FROM public.platform_permission_overrides AS granted
          WHERE granted.user_id = actor.id
            AND granted.permission = 'legal_documents.manage'
            AND granted.effect = 'grant'
        )
        OR EXISTS (
          SELECT 1
          FROM public.platform_permission_overrides AS granted
          WHERE granted.user_id = actor.id
            AND granted.permission = 'legal_documents.manage'
            AND granted.effect = 'grant'
        )
      )
  )
);
```

The CEO config policy is SELECT-only and key-limited. Do not add CEO INSERT, UPDATE, or DELETE policies to `platform_global_configs`. Root Superadmin retains the existing full-access policy. Public config policies must remain unchanged.

## Required database-owner tests

Run as `onecore_api` with transaction-local `app.user_id` set to real test actors; rollback all test data.

1. CEO with default permission can SELECT all private legal document versions created by either CEO or Root.
2. CEO can INSERT only a private `legal/document_version` draft with `owner_user_id` equal to the authenticated actor.
3. CEO can UPDATE a legal document created by Root and Root can UPDATE a legal document created by CEO; the API remains responsible for audit writes and immutable published-version behavior.
4. CEO with an explicit `legal_documents.manage` revoke cannot SELECT, INSERT or UPDATE legal documents and cannot read either protected config key.
5. A non-CEO platform role with an explicit `legal_documents.manage` grant can access legal documents and the two read-only config keys.
6. Root Superadmin retains wildcard legal-document access and existing config management.
7. CEO cannot INSERT/UPDATE/DELETE `platform_global_configs`, and cannot read any other config key through the new policy.
8. An ordinary user without the permission cannot access private legal records or protected config keys.
9. Existing public published-document reads, worker-only SELECT behavior on unrelated portals, tenant isolation, and all existing policies remain unchanged.
10. Verify `portal_workflow_records` and `platform_global_configs` still have RLS and FORCE RLS enabled and that `onecore_api` is the only newly targeted role.

## Rollback

If the owner detects an issue, remove only the four additive policies below; do not drop or alter existing policies:

```sql
DROP POLICY IF EXISTS legal_document_editor_select ON public.portal_workflow_records;
DROP POLICY IF EXISTS legal_document_editor_insert ON public.portal_workflow_records;
DROP POLICY IF EXISTS legal_document_editor_update ON public.portal_workflow_records;
DROP POLICY IF EXISTS legal_document_ceo_config_read ON public.platform_global_configs;
```

After successful owner-side tests, the approved migration must be recorded in the repository's canonical backend migration history using the project's supported migration-generation workflow. Do not hand-edit generated migration history or apply this document directly from the application branch.
