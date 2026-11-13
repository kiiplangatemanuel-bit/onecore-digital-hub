-- Run as the same PostgreSQL owner used by ALEMBIC_DATABASE_URL.
-- This provisions a non-login, NOBYPASSRLS execution role and a separate
-- non-superuser login. Set the login password separately in your secret manager.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
        CREATE ROLE onecore_api NOLOGIN NOSUPERUSER NOBYPASSRLS;
    ELSE
        ALTER ROLE onecore_api NOLOGIN NOSUPERUSER NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_login') THEN
        CREATE ROLE onecore_login LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
    ELSE
        ALTER ROLE onecore_login LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
    END IF;
END
$$;

GRANT onecore_api TO onecore_login;
GRANT USAGE ON SCHEMA public TO onecore_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO onecore_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO onecore_api;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO onecore_api;

-- Default privileges apply to objects created later by the migration-owner role.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO onecore_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO onecore_api;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT EXECUTE ON FUNCTIONS TO onecore_api;
