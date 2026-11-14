# OneCore PostgreSQL backup and restore runbook

## Safety rule

Never restore a production backup over the live OneCore database as a verification test. A restore rehearsal must target a separate empty database or isolated recovery project. Keep the restored target private until access controls, MFA and application smoke tests pass.

## Create and verify a backup

Use a database credential with the required read privileges and TLS. Do not place credentials in command-line arguments or commit them to source control.

```bash
ONECORE_BACKUP_DATABASE_URL="$BACKUP_DATABASE_URL" \
  python apps/api/scripts/postgres_backup.py backup --output /secure-backups/onecore.dump

python apps/api/scripts/postgres_backup.py verify --archive /secure-backups/onecore.dump
```

The script creates a custom-format archive and a JSON manifest containing its byte size and SHA-256 digest. It verifies the archive listing before publishing the manifest.

The archive retains database ACLs and default privileges. The restore target's PostgreSQL cluster must therefore have the OneCore runtime roles provisioned before restore. Run `apps/api/scripts/provision_runtime_roles.sql` against the isolated recovery cluster/database first; this creates the backend and Supabase Data API roles if absent.

## Restore to an isolated empty target

```bash
ONECORE_RESTORE_DATABASE_URL="$ISOLATED_EMPTY_DATABASE_URL" \
  python apps/api/scripts/postgres_backup.py restore \
  --archive /secure-backups/onecore.dump \
  --confirm-target onecore_recovery \
  --allow-restore
```

The script requires an explicit target database name, validates the manifest checksum, refuses a target containing user objects, and performs a core-schema smoke test. It does not use `--clean` or delete existing objects.

## Post-restore acceptance checks

1. Verify the Alembic revision and all required tables.
2. Verify `onecore_api` and worker roles are non-superuser and NOBYPASSRLS.
3. Verify forced RLS and policies on all tenant-owned and account-global identity tables.
4. Verify `anon` and `authenticated` have no direct public-schema table/sequence grants or SECURITY DEFINER function execution.
5. Start the API against the isolated target and verify `/ready`.
6. Run authentication/MFA, tenant/branch isolation, workflow, accounting, document, payment-sandbox and report integration tests.
7. Record restore duration, archive digest, target, migration revision and test results.

## Current verification boundary

GitHub Actions now performs a real `pg_dump` / checksum verification / `pg_restore` rehearsal using a disposable PostgreSQL 16 database. This proves the script and schema can be restored in CI; it is not a restore of the production Supabase backup. Production backup retention and a recovery-point-specific restore still require a separate isolated recovery target and an approved backup artifact.
