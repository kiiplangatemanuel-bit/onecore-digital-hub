"""Allow tenant integrations to remain pending until provider credentials are supplied.

Revision ID: 0160_integration_awaiting_configuration
Revises: 0159_org_integration_credentials_ciphertext
"""
from alembic import op

revision = "0160_integration_awaiting_configuration"
down_revision = "0159_org_integration_credentials_ciphertext"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_org_integration_status", "organization_integrations", type_="check")
    op.create_check_constraint(
        "ck_org_integration_status",
        "organization_integrations",
        "status IN ('draft','awaiting_configuration','configured','verification_pending','verified','production_requested','active','disabled')",
    )


def downgrade():
    op.execute(
        "UPDATE organization_integrations SET status = 'configured' "
        "WHERE status = 'awaiting_configuration'"
    )
    op.drop_constraint("ck_org_integration_status", "organization_integrations", type_="check")
    op.create_check_constraint(
        "ck_org_integration_status",
        "organization_integrations",
        "status IN ('draft','configured','verification_pending','verified','production_requested','active','disabled')",
    )
