"""Allow Healthcare institution types in tenant product profiles.

Revision ID: 0183_healthcare_product_profile_types
Revises: 0182_tertiary_student_temporary_passwords
"""
from alembic import op


revision = "0183_healthcare_product_profile_types"
down_revision = "0182_tertiary_student_temporary_passwords"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_tenant_product_profile_institution_type",
        "tenant_product_profiles",
        type_="check",
    )
    op.create_check_constraint(
        "ck_tenant_product_profile_institution_type",
        "tenant_product_profiles",
        "institution_type IN ('junior_school','senior_school','combined_school','college','tvet','university','custom','hospital','clinic','pharmacy','laboratory')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_tenant_product_profile_institution_type",
        "tenant_product_profiles",
        type_="check",
    )
    op.create_check_constraint(
        "ck_tenant_product_profile_institution_type",
        "tenant_product_profiles",
        "institution_type IN ('junior_school','senior_school','combined_school','college','tvet','university','custom')",
    )
