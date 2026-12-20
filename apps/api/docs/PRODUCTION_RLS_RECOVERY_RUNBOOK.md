# Production RLS recovery — reviewed migration runbook

## Scope and safety

This runbook repairs the existing OneCore API/database deployment. It does not create a second API, database, or tenant data plane. The API remains the only application access path.

**Do not apply ad-hoc RLS policies or edit production rows to clear readiness.** Do not disable the readiness gate, disable/relax RLS, grant BYPASSRLS, or use a superuser as the runtime role.

The last recorded production inspection in `docs/SUPERADMIN_IMPLEMENTATION_TRACKER.md` reported Alembic revision `0073_subscription_price_snapshot`, RLS enabled and forced on 57 `branch_id` tables, and 0/57 with `onecore_branch_scope_restrictive`. This is historical evidence, not a live check; re-read the production catalog before scheduling a migration.

## Identified migration gap

The checked-in migration graph has a second branch that is not represented by the recorded production revision:

1. `0073_public_schema_api_lockdown` (the API-only public-schema grants/RLS boundary)
2. `0074_workflow_email_notifications` (depends on the public-schema lockdown)
3. `0075_tenant_permission_matrix` (merges `0074_workflow_email_notifications` and `0073_subscription_price_snapshot`; creates `organization_role_permissions` and `membership_permission_overrides` with forced tenant RLS)
4. `0076_branch_scope_rls` (adds `onecore_branch_scope_restrictive` to every public table containing `branch_id`)
5. Subsequent revisions through the current repository migration tip `0192_client_invitation_delivery_tracking`. The later graph includes education lifecycle and finance revisions, identity/session hardening, website reviews, client provisioning and invitation delivery tracking; `0191_merge_onecore_security_and_corporate_heads` merges the document-signing and internal-workflow branches before `0192`.

Additional readiness invariants are introduced later in that chain:

- `0097_immutable_audit_events` creates `trg_audit_events_immutable` and the audit-delete control policy.
- `0100_restrict_audit_definer_execution` removes browser-role EXECUTE grants from audit SECURITY DEFINER helpers and grants the predicate to `onecore_api`.

The API readiness check also requires all listed tenant, identity, finance, HR/payroll, platform and workflow tables to exist with ENABLE RLS, FORCE RLS and at least one policy. Therefore, applying only `0076` is insufficient. The first known missing branch-policy revision is `0076`; the overall recorded migration gap is from the production revision `0073_subscription_price_snapshot` to the current migration tip `0192`, including the missing sibling `0073_public_schema_api_lockdown` branch.

## Read-only preflight

Run these checks against the existing production database using an approved read-only/catalog inspection session. Never print connection strings or customer records.

```sql
-- Alembic state. Expect the repository's single current head after the upgrade.
SELECT version_num FROM public.alembic_version ORDER BY version_num;

-- Branch-owned tables missing the exact restrictive policy required by /ready.
SELECT c.relname
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_attribute a ON a.attrelid = c.oid
WHERE n.nspname = 'public'
  AND c.relkind IN ('r', 'p')
  AND a.attname = 'branch_id'
  AND a.attnum > 0
  AND NOT a.attisdropped
  AND NOT EXISTS (
    SELECT 1
    FROM pg_policy p
    JOIN pg_roles r ON r.oid = ANY(p.polroles)
    WHERE p.polrelid = c.oid
      AND p.polname = 'onecore_branch_scope_restrictive'
      AND NOT p.polpermissive
      AND r.rolname = 'onecore_api'
  )
ORDER BY c.relname;

-- Audit INSERT policy and immutable trigger.
SELECT
  EXISTS (
    SELECT 1 FROM pg_policy p
    JOIN pg_class c ON c.oid = p.polrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relname = 'audit_events'
      AND p.polname = 'audit_event_insert' AND p.polcmd = 'a'
  ) AS audit_insert_policy_present,
  EXISTS (
    SELECT 1 FROM pg_trigger t
    JOIN pg_class c ON c.oid = t.tgrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relname = 'audit_events'
      AND t.tgname = 'trg_audit_events_immutable'
      AND t.tgenabled IN ('O', 'A') AND NOT t.tgisinternal
  ) AS audit_immutable_trigger_enabled;

-- Runtime role must be least-privilege and must not bypass RLS.
SELECT rolname, rolsuper, rolbypassrls
FROM pg_roles
WHERE rolname = 'onecore_api';
```

Also compare the table catalog with the `required_tables` tuple in `apps/api/app/main.py`; every required table must exist and have `relrowsecurity = true`, `relforcerowsecurity = true`, and at least one policy. This comparison is schema-only and must not query tenant rows.

## Controlled repair procedure

1. Confirm the live `alembic_version` state and read-only catalog results. Reconcile them with this runbook; do not rely solely on the historical tracker.
2. Take and verify a production backup. Confirm a restore rehearsal is available and record the recovery point.
3. Review the complete migration SQL from the actual production revision to `0192_client_invitation_delivery_tracking`, including all merge parents. First run `alembic heads` and `alembic history` from the exact release commit; stop if the graph has more than one head or differs from the reviewed chain. Confirm expected table/column/index state and grants before execution.
4. Validate the full upgrade on an isolated restored copy of the production schema/data, or an equivalent protected rehearsal. Run the backend migration, RLS, branch-isolation, audit-immutability, auth/MFA and API integration suites.
5. Schedule a controlled migration window. Use the existing Render API service's approved migration mechanism and the existing production database. Do not run migrations from an unreviewed ad-hoc shell or from multiple API replicas concurrently.
6. Apply the complete Alembic upgrade to the repository head only after the preflight and restore checks pass. Do not hand-edit `alembic_version`.
7. Re-run all read-only catalog checks, verify the runtime role, and run positive and negative tenant/branch isolation tests through the API.
8. Verify `GET /ready` returns `{"status":"ready","service":"onecore-api"}`, then verify login and MFA for both administrator and organization accounts.
9. Keep the prior API deployment available for application rollback, but do not downgrade security migrations blindly. In particular, `0076` downgrade drops branch restrictions, `0075` downgrade drops tenant permission data, and `0097` downgrade removes audit immutability controls. Any database rollback requires a separately reviewed restore plan.

## Acceptance criteria

- Alembic reports exactly one head, `0192_client_invitation_delivery_tracking`, after confirming that this remains the head of the exact release commit.
- Every table required by `_verify_rls_database_boundary` exists and has ENABLE + FORCE RLS + a policy.
- Every public table with `branch_id` has the restrictive `onecore_branch_scope_restrictive` policy for `onecore_api`.
- `audit_event_insert` exists and the enabled `trg_audit_events_immutable` trigger is present.
- `onecore_api` is neither superuser nor BYPASSRLS.
- Tenant and branch cross-scope negative tests pass; no production tenant rows are modified by validation.
- `/ready`, customer login, administrator login and MFA pass after deployment.

## Explicit non-actions

This runbook does not execute migrations, change grants, create/drop policies, modify customer data, weaken RLS, change credentials, or deploy the API. Those actions require the controlled procedure above.
