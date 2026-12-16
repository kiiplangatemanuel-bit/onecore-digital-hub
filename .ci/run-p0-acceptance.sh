#!/usr/bin/env bash
set -Eeuo pipefail

ARTIFACT_DIR="/workspace/artifacts/p0-acceptance"
mkdir -p "$ARTIFACT_DIR"
exec > >(tee -a "$ARTIFACT_DIR/runner.log") 2>&1

started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "ONECORE P0 ISOLATED ACCEPTANCE"
echo "started_at=$started_at"
echo "git_ref=${RENDER_GIT_BRANCH:-fix/education-lifecycle-schema-0171}"
echo "commit=${RENDER_GIT_COMMIT:-unknown}"
echo "postgres_version=$(postgres --version)"
echo "python_version=$(python --version)"
echo "bun_version=$(bun --version)"

finish() {
  status=$?
  echo "exit_code=$status"
  echo "finished_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf '%s\n' "$status" > "$ARTIFACT_DIR/exit-code.txt"
  exit "$status"
}
trap finish EXIT

# Start a fresh PostgreSQL 17 cluster inside this disposable container.
PGDATA="/var/lib/postgresql/data"
mkdir -p "$PGDATA"
chown -R postgres:postgres "$PGDATA"
if [[ ! -s "$PGDATA/PG_VERSION" ]]; then
  su postgres -s /bin/bash -c "/usr/lib/postgresql/17/bin/initdb -D '$PGDATA' --auth-local=trust --auth-host=trust"
fi
su postgres -s /bin/bash -c "/usr/lib/postgresql/17/bin/pg_ctl -D '$PGDATA' -o '-h 127.0.0.1 -p 5432' -w start"
createdb -h 127.0.0.1 -U postgres onecore_test
createdb -h 127.0.0.1 -U postgres onecore_restore_test

export APP_ENV=development
export SECRET_KEY="onecore-p0-isolated-acceptance-only-secret-key"
export MFA_ENCRYPTION_KEY="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
export DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:5432/onecore_test"
export SUPABASE_DB_URL="$DATABASE_URL"
export ALEMBIC_DATABASE_URL="$DATABASE_URL"
export ONECORE_POSTGRES_ACCEPTANCE_URL="$DATABASE_URL"
export ONECORE_CI_RLS_ROLE="onecore_api"
export PYTHONPATH="/workspace/apps/api"
export ONECORE_BACKUP_DATABASE_URL="postgresql://postgres@127.0.0.1:5432/onecore_test"
export ONECORE_RESTORE_DATABASE_URL="postgresql://postgres@127.0.0.1:5432/onecore_restore_test"

cd /workspace/apps/api

echo "STAGE: production runtime role provisioning"
psql "$ONECORE_BACKUP_DATABASE_URL" -v ON_ERROR_STOP=1 -f scripts/provision_runtime_roles.sql

echo "STAGE: single Alembic head and clean PostgreSQL upgrade"
head_count="$(alembic heads | grep -c '(head)' || true)"
test "$head_count" -eq 1
alembic upgrade head
alembic current

echo "STAGE: NOBYPASSRLS runtime role and least-privilege grants"
python - <<'PY'
import os
from sqlalchemy import create_engine, text

engine = create_engine(os.environ["SUPABASE_DB_URL"], isolation_level="AUTOCOMMIT")
try:
    with engine.connect() as connection:
        connection.execute(text("""
            DO $onecore$ BEGIN
              IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_ci_runtime') THEN
                CREATE ROLE onecore_ci_runtime NOLOGIN NOSUPERUSER NOCREATEDB
                  NOCREATEROLE NOINHERIT NOBYPASSRLS;
              END IF;
            END $onecore$
        """))
        connection.execute(text("GRANT USAGE ON SCHEMA public TO onecore_ci_runtime"))
        connection.execute(text(
            "GRANT SELECT ON TABLE public.users, public.organizations, public.branches, "
            "public.membership_permission_overrides, public.organization_role_permissions "
            "TO onecore_ci_runtime"
        ))
        connection.execute(text(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "
            "public.memberships, public.records, public.audit_events, "
            "public.developer_webhook_endpoints, public.developer_webhook_deliveries, "
            "public.sacco_members, public.sacco_financial_transactions, public.sacco_ledger_entries, "
            "public.sacco_loan_products, public.sacco_loan_applications, public.sacco_loan_guarantors, "
            "public.sacco_loan_collateral, public.sacco_loan_installments, "
            "public.sacco_loan_disbursements, public.sacco_loan_repayments, "
            "public.sacco_loan_repayment_allocations, public.sacco_loan_repayment_journal_lines "
            "TO onecore_ci_runtime"
        ))
        connection.execute(text(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO onecore_ci_runtime"
        ))
        connection.execute(text(
            "GRANT SELECT, INSERT ON TABLE public.identity_email_deliveries TO onecore_ci_runtime"
        ))
        connection.execute(text(
            "GRANT UPDATE (status, last_error, updated_at) "
            "ON TABLE public.identity_email_deliveries TO onecore_ci_runtime"
        ))
        connection.execute(text(
            "GRANT EXECUTE ON FUNCTION public.onecore_is_org_admin(integer), "
            "public.onecore_is_platform_admin(), public.onecore_is_org_owner(integer) "
            "TO onecore_ci_runtime"
        ))
finally:
    engine.dispose()
PY

echo "STAGE: complete PostgreSQL downgrade to base and re-upgrade"
alembic downgrade base
alembic upgrade head
alembic current

echo "STAGE: backend API, migration and tenant-isolation tests"
python -m pytest -q --junitxml="$ARTIFACT_DIR/backend-junit.xml" 2>&1 | tee "$ARTIFACT_DIR/backend-tests.log"

echo "STAGE: POS bridge command delivery and recovery tests"
cd /workspace
python -m pytest -q apps/pos-bridge/tests/test_bridge.py 2>&1 | tee "$ARTIFACT_DIR/pos-bridge-tests.log"

echo "STAGE: PostgreSQL backup, checksum and isolated restore rehearsal"
pg_dump --version
pg_restore --version
python apps/api/scripts/postgres_backup.py backup --output "$ARTIFACT_DIR/onecore-ci-backup.dump"
python apps/api/scripts/postgres_backup.py verify --archive "$ARTIFACT_DIR/onecore-ci-backup.dump"
ONECORE_RESTORE_DATABASE_URL="$ONECORE_RESTORE_DATABASE_URL" \
  python apps/api/scripts/postgres_backup.py restore --archive "$ARTIFACT_DIR/onecore-ci-backup.dump" \
  --confirm-target onecore_restore_test --allow-restore

echo "STAGE: FastAPI readiness and security smoke checks"
cd /workspace/apps/api
nohup python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > "$ARTIFACT_DIR/api.log" 2>&1 &
api_pid=$!
api_ready=0
for attempt in $(seq 1 30); do
  if curl --fail --silent http://127.0.0.1:8000/ready >/dev/null; then
    api_ready=1
    break
  fi
  sleep 2
done
if [[ "$api_ready" -ne 1 ]]; then
  cat "$ARTIFACT_DIR/api.log"
  exit 1
fi
python scripts/smoke_check.py --base-url http://127.0.0.1:8000

echo "STAGE: frontend API live integration"
cd /workspace/apps/web
bun install --frozen-lockfile
VITE_ONECORE_API_URL=http://127.0.0.1:8000 bunx vitest run src/test/api-live.integration.test.ts

echo "STAGE: apps/web lint, type-check, production build and unit tests"
bun run lint 2>&1 | tee "$ARTIFACT_DIR/web-lint.log"
bunx tsc --noEmit 2>&1 | tee "$ARTIFACT_DIR/web-typecheck.log"
bun run build 2>&1 | tee "$ARTIFACT_DIR/web-build.log"
bun run preview -- --host 127.0.0.1 --port 4173 > "$ARTIFACT_DIR/web-preview.log" 2>&1 &
preview_pid=$!
preview_ready=0
for attempt in $(seq 1 30); do
  if curl --fail --silent --output "$ARTIFACT_DIR/homepage.html" http://127.0.0.1:4173/; then
    preview_ready=1
    break
  fi
  sleep 1
done
test "$preview_ready" -eq 1
test -s "$ARTIFACT_DIR/homepage.html"
curl --fail --silent --show-error --output "$ARTIFACT_DIR/admin-login.html" http://127.0.0.1:4173/admin/login
test -s "$ARTIFACT_DIR/admin-login.html"
kill "$preview_pid" 2>/dev/null || true
bun run test 2>&1 | tee "$ARTIFACT_DIR/web-tests.log"

echo "STAGE: canonical root frontend lint, type-check, build and unit tests"
cd /workspace
bun install --frozen-lockfile
bun run lint 2>&1 | tee "$ARTIFACT_DIR/root-lint.log"
bunx tsc --noEmit 2>&1 | tee "$ARTIFACT_DIR/root-typecheck.log"
bun run build 2>&1 | tee "$ARTIFACT_DIR/root-build.log"
bun run test 2>&1 | tee "$ARTIFACT_DIR/root-tests.log"

echo "ALL P0 ISOLATED ACCEPTANCE STAGES PASSED"
