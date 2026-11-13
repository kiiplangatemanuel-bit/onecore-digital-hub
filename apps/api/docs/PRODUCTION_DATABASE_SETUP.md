# Production PostgreSQL and tenant-runtime setup

OneCore uses two distinct PostgreSQL credentials in production:

- `ALEMBIC_DATABASE_URL`: migration-owner connection. It applies Alembic schema changes at container startup and must have DDL privileges.
- `DATABASE_URL`: application login connection for `onecore_login`. It must be a non-superuser, `NOBYPASSRLS` login.
- `ONECORE_DATABASE_RUNTIME_ROLE=onecore_api`: each SQLAlchemy ORM transaction switches locally to this `NOLOGIN NOBYPASSRLS` role. Tenant RLS policies still decide which organization rows are visible.

## Provision roles before the first production deploy

Run the checked-in SQL as the same database owner that will be used in `ALEMBIC_DATABASE_URL`:

```bash
psql "$ALEMBIC_DATABASE_URL" -v ON_ERROR_STOP=1 -f scripts/provision_runtime_roles.sql
```

Then set a strong unique password for the runtime login in the database provider's SQL console or administrative tooling:

```sql
ALTER ROLE onecore_login WITH PASSWORD 'REPLACE_WITH_A_NEW_RANDOM_PASSWORD';
```

Do not commit that password or paste it into GitHub. Store it only in Render's encrypted environment settings.

## Render environment values

Set these on the `onecore-api` service:

- `DATABASE_URL`: PostgreSQL URI using `onecore_login` and SSL, e.g. `postgresql+psycopg://onecore_login:<password>@<host>:5432/<database>?sslmode=require`.
- `ALEMBIC_DATABASE_URL`: separate migration-owner URI, e.g. `postgresql+psycopg://<migration-owner>:<password>@<host>:5432/<database>?sslmode=require`.
- `ONECORE_DATABASE_RUNTIME_ROLE`: `onecore_api`.

The login role is intentionally `NOINHERIT`; the API explicitly uses `SET LOCAL ROLE onecore_api` inside ORM transactions. The readiness endpoint verifies the login itself is not privileged, while runtime ORM transactions verify the effective role is NOBYPASSRLS.

## Safe rollout order

1. Provision the roles and default privileges using the SQL above.
2. Set both connection URLs in Render without exposing either in source control.
3. Deploy the API. The Docker entrypoint runs `alembic upgrade heads` using the migration-owner URL before starting Uvicorn.
4. Verify `/health` and `/ready`, then run the PostgreSQL RLS and API integration tests.
5. Do not switch the application to a superuser or a role with `BYPASSRLS` to work around permission errors. Fix the grants or policies instead.

The CI workflow uses a disposable PostgreSQL 16 database and a separate NOBYPASSRLS test role. It does not access or modify production data.
