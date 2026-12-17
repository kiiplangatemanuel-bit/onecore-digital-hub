"""Add service_packages, tenant_product_profiles, and tenant_provisioning_jobs with forced RLS.

Revision ID: 0179_product_client_provisioning
Revises: 0178_website_reviews
"""
from alembic import op
import sqlalchemy as sa

from app.core.product_registry import SERVICE_PACKAGE_DEFAULTS


revision = "0179_product_client_provisioning"
down_revision = "0178_website_reviews"
branch_labels = None
depends_on = None


def _grant_sequence(bind, table_name: str) -> None:
    sequence = bind.execute(
        sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
        {"table_name": f"public.{table_name}"},
    ).scalar_one_or_none()
    if sequence:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def upgrade() -> None:
    op.create_table(
        "service_packages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("package_code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("product_key", sa.String(100), nullable=False, server_default="onecore-education"),
        sa.Column("included_modules", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("permitted_modules", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("max_users", sa.Integer(), nullable=True),
        sa.Column("max_students", sa.Integer(), nullable=True),
        sa.Column("storage_limit_gb", sa.Integer(), nullable=True),
        sa.Column("support_level", sa.String(32), nullable=False, server_default="standard"),
        sa.Column("subscription_term_months", sa.Integer(), nullable=False, server_default="12"),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("max_users IS NULL OR max_users > 0", name="ck_service_package_max_users"),
        sa.CheckConstraint("max_students IS NULL OR max_students > 0", name="ck_service_package_max_students"),
        sa.CheckConstraint("storage_limit_gb IS NULL OR storage_limit_gb > 0", name="ck_service_package_storage_gb"),
        sa.CheckConstraint("subscription_term_months > 0", name="ck_service_package_term_months"),
        sa.CheckConstraint(
            "support_level IN ('standard','priority','dedicated','custom')",
            name="ck_service_package_support_level",
        ),
    )
    op.create_index("ix_service_packages_package_code", "service_packages", ["package_code"])
    op.create_index("ix_service_packages_product_key", "service_packages", ["product_key"])

    op.create_table(
        "tenant_product_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("product_key", sa.String(100), nullable=False, server_default="onecore-education"),
        sa.Column("institution_type", sa.String(40), nullable=False, server_default="junior_school"),
        sa.Column("custom_institution_type_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("legal_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("display_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("registration_number", sa.String(100), nullable=False, server_default=""),
        sa.Column("county_region", sa.String(120), nullable=False, server_default=""),
        sa.Column("contact_email", sa.String(320), nullable=False, server_default=""),
        sa.Column("contact_phone", sa.String(40), nullable=False, server_default=""),
        sa.Column("website_url", sa.String(300), nullable=False, server_default=""),
        sa.Column("logo_url", sa.String(500), nullable=False, server_default=""),
        sa.Column("primary_color", sa.String(20), nullable=False, server_default="#b91c2b"),
        sa.Column("secondary_color", sa.String(20), nullable=False, server_default="#0f172a"),
        sa.Column("default_language", sa.String(16), nullable=False, server_default="en"),
        sa.Column("academic_year_label", sa.String(64), nullable=False, server_default="2026"),
        sa.Column("grading_system", sa.String(32), nullable=False, server_default="cbc"),
        sa.Column("academic_structure_config", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("package_code", sa.String(40), nullable=False, server_default="standard"),
        sa.Column("package_limits", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("enabled_education_modules", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.Column(
            "provisioned_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "provisioned_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "institution_type IN ('junior_school','senior_school','combined_school','college','tvet','university','custom')",
            name="ck_tenant_product_profile_institution_type",
        ),
        sa.CheckConstraint("status IN ('active','suspended')", name="ck_tenant_product_profile_status"),
    )
    op.create_index("ix_tenant_product_profiles_organization_id", "tenant_product_profiles", ["organization_id"])
    op.create_index("ix_tenant_product_profiles_product_key", "tenant_product_profiles", ["product_key"])
    op.create_index("ix_tenant_product_profiles_institution_type", "tenant_product_profiles", ["institution_type"])
    op.create_index(
        "ix_tenant_product_profile_product_status",
        "tenant_product_profiles",
        ["product_key", "status"],
    )

    op.create_table(
        "tenant_provisioning_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organization_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True),
        sa.Column("product_key", sa.String(100), nullable=False),
        sa.Column("institution_type", sa.String(40), nullable=False),
        sa.Column("package_code", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="completed"),
        sa.Column("request_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("result_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "created_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("status IN ('completed','failed')", name="ck_tenant_provisioning_job_status"),
    )
    op.create_index("ix_tenant_provisioning_jobs_organization_id", "tenant_provisioning_jobs", ["organization_id"])
    op.create_index("ix_tenant_provisioning_jobs_idempotency_key", "tenant_provisioning_jobs", ["idempotency_key"])
    op.create_index(
        "ix_tenant_provisioning_job_org_created",
        "tenant_provisioning_jobs",
        ["organization_id", "created_at"],
    )

    bind = op.get_bind()
    packages_table = sa.table(
        "service_packages",
        sa.column("package_code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("product_key", sa.String),
        sa.column("included_modules", sa.JSON),
        sa.column("permitted_modules", sa.JSON),
        sa.column("max_users", sa.Integer),
        sa.column("max_students", sa.Integer),
        sa.column("storage_limit_gb", sa.Integer),
        sa.column("support_level", sa.String),
        sa.column("subscription_term_months", sa.Integer),
        sa.column("is_system", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("metadata", sa.JSON),
    )
    op.bulk_insert(
        packages_table,
        [
            {
                "package_code": pkg["package_code"],
                "name": pkg["name"],
                "description": pkg["description"],
                "product_key": pkg["product_key"],
                "included_modules": pkg["included_modules"],
                "permitted_modules": pkg["permitted_modules"],
                "max_users": pkg["max_users"],
                "max_students": pkg["max_students"],
                "storage_limit_gb": pkg["storage_limit_gb"],
                "support_level": pkg["support_level"],
                "subscription_term_months": pkg["subscription_term_months"],
                "is_system": True,
                "is_active": True,
                "metadata": {"managed_by": "onecore_product_centre"},
            }
            for pkg in SERVICE_PACKAGE_DEFAULTS
        ],
    )

    products_table = sa.table(
        "platform_products",
        sa.column("product_key", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("category", sa.String),
        sa.column("status", sa.String),
        sa.column("current_version", sa.String),
        sa.column("metadata", sa.JSON),
    )
    existing_edu = bind.execute(
        sa.select(products_table.c.product_key).where(
            products_table.c.product_key == "onecore-education"
        )
    ).first()
    if not existing_edu:
        op.bulk_insert(
            products_table,
            [
                {
                    "product_key": "onecore-education",
                    "name": "OneCore Education",
                    "description": (
                        "Unified multi-tenant education management platform for schools, "
                        "colleges, TVET institutions, and universities."
                    ),
                    "category": "education",
                    "status": "active",
                    "current_version": "1.0.0",
                    "metadata": {
                        "managed_by": "onecore_product_centre",
                        "development_priority": 1,
                        "release_status": "active",
                        "public_listing": True,
                    },
                }
            ],
        )

    if bind.dialect.name != "postgresql":
        return

    for table_name in ("service_packages", "tenant_product_profiles", "tenant_provisioning_jobs"):
        op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM PUBLIC")
        op.execute(f"ALTER TABLE public.{table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table_name} FORCE ROW LEVEL SECURITY")

    op.execute("""
        CREATE POLICY service_packages_read
        ON public.service_packages
        FOR SELECT
        USING (true)
    """)
    op.execute("""
        CREATE POLICY service_packages_platform_write
        ON public.service_packages
        FOR ALL
        USING (public.onecore_is_platform_admin())
        WITH CHECK (public.onecore_is_platform_admin())
    """)

    op.execute("""
        CREATE POLICY tenant_product_profiles_select
        ON public.tenant_product_profiles
        FOR SELECT
        USING (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            OR public.onecore_is_platform_admin()
        )
    """)
    op.execute("""
        CREATE POLICY tenant_product_profiles_write
        ON public.tenant_product_profiles
        FOR ALL
        USING (public.onecore_is_platform_admin())
        WITH CHECK (public.onecore_is_platform_admin())
    """)

    op.execute("""
        CREATE POLICY tenant_provisioning_jobs_select
        ON public.tenant_provisioning_jobs
        FOR SELECT
        USING (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::integer
            OR public.onecore_is_platform_admin()
        )
    """)
    op.execute("""
        CREATE POLICY tenant_provisioning_jobs_write
        ON public.tenant_provisioning_jobs
        FOR ALL
        USING (public.onecore_is_platform_admin())
        WITH CHECK (public.onecore_is_platform_admin())
    """)

    role_exists = bind.execute(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
    ).scalar_one()
    if role_exists:
        for table_name in ("service_packages", "tenant_product_profiles", "tenant_provisioning_jobs"):
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table_name} TO onecore_api")
            _grant_sequence(bind, table_name)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for policy, table_name in (
            ("tenant_provisioning_jobs_write", "tenant_provisioning_jobs"),
            ("tenant_provisioning_jobs_select", "tenant_provisioning_jobs"),
            ("tenant_product_profiles_write", "tenant_product_profiles"),
            ("tenant_product_profiles_select", "tenant_product_profiles"),
            ("service_packages_platform_write", "service_packages"),
            ("service_packages_read", "service_packages"),
        ):
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table_name}")
        for table_name in ("tenant_provisioning_jobs", "tenant_product_profiles", "service_packages"):
            op.execute(f"ALTER TABLE public.{table_name} NO FORCE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table_name} DISABLE ROW LEVEL SECURITY")
            role_exists = bind.execute(
                sa.text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api')")
            ).scalar_one()
            if role_exists:
                op.execute(f"REVOKE ALL ON TABLE public.{table_name} FROM onecore_api")

    op.drop_index("ix_tenant_provisioning_job_org_created", table_name="tenant_provisioning_jobs")
    op.drop_index("ix_tenant_provisioning_jobs_idempotency_key", table_name="tenant_provisioning_jobs")
    op.drop_index("ix_tenant_provisioning_jobs_organization_id", table_name="tenant_provisioning_jobs")
    op.drop_table("tenant_provisioning_jobs")

    op.drop_index("ix_tenant_product_profile_product_status", table_name="tenant_product_profiles")
    op.drop_index("ix_tenant_product_profiles_institution_type", table_name="tenant_product_profiles")
    op.drop_index("ix_tenant_product_profiles_product_key", table_name="tenant_product_profiles")
    op.drop_index("ix_tenant_product_profiles_organization_id", table_name="tenant_product_profiles")
    op.drop_table("tenant_product_profiles")

    op.drop_index("ix_service_packages_product_key", table_name="service_packages")
    op.drop_index("ix_service_packages_package_code", table_name="service_packages")
    op.drop_table("service_packages")
