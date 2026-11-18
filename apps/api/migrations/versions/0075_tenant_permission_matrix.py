"""Persist organization role permissions and member-level overrides."""
from alembic import op
import sqlalchemy as sa

revision = "0075_tenant_permission_matrix"
down_revision = ("0074_workflow_email_notifications", "0073_subscription_price_snapshot")
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organization_role_permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("role_code", sa.String(50), nullable=False),
        sa.Column("permission_key", sa.String(140), nullable=False),
        sa.Column("allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "uq_org_role_permission_key", "organization_role_permissions",
        ["organization_id", "role_code", "permission_key"], unique=True,
    )
    op.create_index(
        "ix_organization_role_permissions_organization_id",
        "organization_role_permissions", ["organization_id"],
    )
    op.create_table(
        "membership_permission_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("membership_id", sa.Integer(), sa.ForeignKey("memberships.id"), nullable=False),
        sa.Column("permission_key", sa.String(140), nullable=False),
        sa.Column("allowed", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False, server_default=""),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "uq_membership_permission_override", "membership_permission_overrides",
        ["organization_id", "membership_id", "permission_key"], unique=True,
    )
    op.create_index(
        "ix_membership_permission_overrides_organization_id",
        "membership_permission_overrides", ["organization_id"],
    )
    op.create_index(
        "ix_membership_permission_overrides_membership_id",
        "membership_permission_overrides", ["membership_id"],
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table in ("organization_role_permissions", "membership_permission_overrides"):
            op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")
            op.execute(f"""
                CREATE POLICY onecore_tenant_scope ON public.{table}
                FOR ALL TO onecore_api
                USING (
                    organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
                )
                WITH CHECK (
                    organization_id = NULLIF(current_setting('app.organization_id', true), '')::bigint
                )
            """)
            op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.{table} TO onecore_api")
            sequence = bind.execute(
                sa.text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
                {"table_name": f"public.{table}"},
            ).scalar_one_or_none()
            if sequence:
                op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {sequence} TO onecore_api")


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.membership_permission_overrides")
        op.execute("DROP POLICY IF EXISTS onecore_tenant_scope ON public.organization_role_permissions")
    op.drop_table("membership_permission_overrides")
    op.drop_table("organization_role_permissions")
