-- Run as the PostgreSQL migration-owner role before applying Alembic migrations.
-- The migrations grant the API and worker roles narrowly scoped table/column rights.
-- Do not add broad table UPDATE/DELETE grants here: SACCO ledger and approval
-- permissions are intentionally column-scoped by the migration chain.

DO $$
BEGIN
    -- Supabase Data API roles are present in production; create equivalent
    -- locked-down roles in disposable PostgreSQL CI databases.
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        CREATE ROLE anon NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        CREATE ROLE authenticated NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api') THEN
        CREATE ROLE onecore_api NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    ELSE
        ALTER ROLE onecore_api NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_login') THEN
        CREATE ROLE onecore_login LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    ELSE
        ALTER ROLE onecore_login LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_identity_email_worker') THEN
        CREATE ROLE onecore_identity_email_worker LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    ELSE
        ALTER ROLE onecore_identity_email_worker LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END
$$;

GRANT onecore_api TO onecore_login;
GRANT USAGE ON SCHEMA public TO onecore_api, onecore_identity_email_worker;
