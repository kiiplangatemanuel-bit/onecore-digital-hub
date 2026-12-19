import logging
import os

from alembic import context
from sqlalchemy import engine_from_config, pool, text
from app.core.config import settings
from app.core.database import Base, normalized_database_url
from app.core import models  # noqa: F401 - register all mapped tables
from app.core import education_models  # noqa: F401 - register higher-education tables
from app.core import education_academic_models  # noqa: F401 - register university academic tables
from app.core import education_exam_models  # noqa: F401 - register university examination tables
from app.core import mpesa_settlement_models  # noqa: F401 - register Safaricom settlement evidence
from app.core import education_finance_models  # noqa: F401 - register university finance tables
from app.core import education_student_lifecycle_models  # noqa: F401 - register student services and graduation tables
from app.core import inventory_models  # noqa: F401 - register extended inventory tables
from app.core import procurement_workflow_models  # noqa: F401 - register procurement workflow tables
from app.core import pos_completion_models  # noqa: F401 - register POS completion tables
from app.core import hr_payroll_models  # noqa: F401 - register HR/payroll tables
from app.core import hr_workforce_models  # noqa: F401 - register HR workforce, interview, onboarding and offer tables
from app.core import finance_ops_models  # noqa: F401 - register FX and statutory remittance tables
from app.core import identity_models  # noqa: F401 - register account session and portal assurance tables
from app.core import sacco_models  # noqa: F401 - register SACCO membership tables
from app.core import sacco_loan_models  # noqa: F401 - register SACCO loan tables
from app.core import platform_commerce_models  # noqa: F401 - register subscription and document tables
from app.core import platform_control_models  # noqa: F401 - register platform feature flags
from app.core import platform_operations_models  # noqa: F401 - register maintenance and incident records
from app.core import platform_catalog_models  # noqa: F401 - register products, global config and tenant entitlements

config = context.config
logger = logging.getLogger("alembic.env")

# Identify the selected source without ever logging credentials. DATABASE_URL
# must beat the legacy SUPABASE_DB_URL fallback unless an explicit migration URL
# was supplied.
if settings.alembic_database_url.strip():
    database_url_source = "ALEMBIC_DATABASE_URL"
elif settings.database_url.strip() and settings.database_url.strip() != "sqlite:///./onecore.db":
    database_url_source = "DATABASE_URL"
elif settings.supabase_db_url.strip():
    database_url_source = "SUPABASE_DB_URL"
else:
    database_url_source = "DATABASE_URL"

# Keep the parsed SQLAlchemy URL until it is rendered deliberately. str(URL)
# masks the password as "***", which causes PostgreSQL authentication failures
# when Alembic later parses that string and attempts to connect.
database_url = normalized_database_url(settings.alembic_connection_url)
database_host = (database_url.host or "").lower()
database_username = database_url.username or ""
if database_host.endswith(".pooler.supabase.com") and "." not in database_username:
    raise RuntimeError(
        "The selected Supabase shared-pooler URL requires a project-qualified "
        "username (for example postgres.<project-ref>). "
        f"Selected source: {database_url_source}; username is not project-qualified."
    )
logger.info(
    "Alembic database target selected: source=%s host=%s port=%s database=%s username=%s",
    database_url_source,
    database_url.host or "",
    database_url.port or "",
    database_url.database or "",
    database_username,
)
database_url_for_config = database_url.render_as_string(hide_password=False)
# Alembic ConfigParser treats '%' as interpolation syntax, so escape it here.
config.set_main_option("sqlalchemy.url", database_url_for_config.replace("%", "%%"))
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(
        url=database_url_for_config,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        # Render's disposable PostgreSQL database lacks Supabase's built-in
        # API roles. Provision locked-down equivalents before security migrations.
        # This branch is Render-only; production Supabase remains unchanged.
        if connection.dialect.name == "postgresql" and os.getenv("RENDER", "").strip().lower() == "true":
            connection.execute(text("""
                DO $onecore_roles$
                BEGIN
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
                    END IF;
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_identity_email_worker') THEN
                        CREATE ROLE onecore_identity_email_worker LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
                    END IF;
                END
                $onecore_roles$;
            """))
            connection.execute(text("GRANT onecore_api TO onecore_login"))
            # Render DATABASE_URL's migration-owner login also opens API sessions.
            connection.execute(text("GRANT onecore_api TO CURRENT_USER"))
            connection.execute(text("GRANT USAGE ON SCHEMA public TO onecore_api, onecore_identity_email_worker"))
            connection.commit()
        # Alembic's default version_num is VARCHAR(32), but this repository has
        # historical revision identifiers longer than 32 characters. SQLite
        # does not enforce VARCHAR length, while PostgreSQL does. Widen/create
        # the version table before Alembic records any revision on PostgreSQL.
        if connection.dialect.name == "postgresql":
            connection.execute(text(
                "CREATE TABLE IF NOT EXISTS alembic_version "
                "(version_num VARCHAR(255) NOT NULL PRIMARY KEY)"
            ))
            connection.execute(text(
                "ALTER TABLE alembic_version "
                "ALTER COLUMN version_num TYPE VARCHAR(255)"
            ))
            connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
