# Production PostgreSQL and tenant-runtime setup

OneCore uses separate credentials for the API, schema migrations, and narrowly scoped identity-email outbox access. Email processing runs inside the API process; the email database login is not a separate worker service:

- `DATABASE_URL`: non-superuser login URL for `onecore_login`.
- `ONECORE_DATABASE_RUNTIME_ROLE=onecore_api`: each API ORM transaction switches locally to this pre-provisioned `NOLOGIN NOBYPASSRLS` role.
- `ALEMBIC_DATABASE_URL`: migration-owner URL with DDL privileges. It is used only by Alembic at container startup.
- `IDENTITY_EMAIL_WORKER_DATABASE_URL`: dedicated login URL for `onecore_identity_email_worker`, used by the email dispatcher running inside the existing API service. It is not a separate process or Render service.

## Provision roles before the first production migration

Run the checked-in SQL as the same PostgreSQL owner that will be used by `ALEMBIC_DATABASE_URL`:

```bash
psql "$ALEMBIC_DATABASE_URL" -v ON_ERROR_STOP=1 -f scripts/provision_runtime_roles.sql
```

Set strong, unique passwords using the provider's SQL console or administrative tooling:

```sql
ALTER ROLE onecore_login WITH PASSWORD 'REPLACE_WITH_A_NEW_RANDOM_PASSWORD';
ALTER ROLE onecore_identity_email_worker WITH PASSWORD 'REPLACE_WITH_A_DIFFERENT_RANDOM_PASSWORD';
```

Do not commit either password or paste it into GitHub. Store them only in Render's encrypted environment settings.

**Important:** the provisioning script intentionally does not grant broad table privileges. The Alembic migrations apply the API's narrow grants, including column-level update permissions for SACCO approvals and immutable ledgers, and the email dispatcher's outbox permissions. Do not add general UPDATE or DELETE grants to `onecore_api`.

## Render environment values

Set these on the `onecore-api` service:

- `DATABASE_URL`: PostgreSQL URI using `onecore_login` and SSL, e.g. `postgresql+psycopg://onecore_login:<password>@<host>:5432/<database>?sslmode=require`.
- `ALEMBIC_DATABASE_URL`: separate migration-owner URI, e.g. `postgresql+psycopg://<migration-owner>:<password>@<host>:5432/<database>?sslmode=require`.
- `ONECORE_DATABASE_RUNTIME_ROLE`: `onecore_api`.

Configure `IDENTITY_EMAIL_WORKER_DATABASE_URL` as a secret on the existing `onecore-digital-hub` API service using the `onecore_identity_email_worker` login. The API lifespan starts the email dispatcher and reads the provider/encryption settings from that same service environment. Do not deploy a separate email Render service.

The API login is `NOINHERIT), so it must explicitly switch to `onecore_api` within ORM transactions. The readiness endpoint checks that the login itself is not privileged, while runtime transactions check that the effective role is NOBYPASSRLS.

## Safe rollout order

1. Provision the roles and schema usage using the SQL above.
2. Set the runtime and migration-owner connection URLs in Render without exposing either in source control.
3. Deploy the API. The Docker entrypoint runs `alembic upgrade heads` with the migration-owner URL before starting Uvicorn on Render's `PORT`.
4. Verify `/health` and `/ready`, then run the PostgreSQL RLS and frontend/API integration checks.
5. Never switch the application to a superuser or a role with `BYPASSRLS` to work around permission errors. Fix the specific grant or policy instead.

The GitHub Actions workflow uses a disposable PostgreSQL 16 database, pre-provisions the API and worker roles before migrations, and exercises RLS under a separate CI-only role. It does not access or modify production data.
