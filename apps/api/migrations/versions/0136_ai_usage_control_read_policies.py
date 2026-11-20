"""Allow API enforcement to read only the safe global AI policy and own-org AI override.

Revision ID: 0136_ai_usage_control_read_policies
Revises: 0135_public_ai_visitor_quota
"""
from alembic import op

revision = "0136_ai_usage_control_read_policies"
down_revision = "0135_public_ai_visitor_quota"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    op.execute("""
        CREATE POLICY platform_ai_controls_public_read
        ON public.platform_global_configs FOR SELECT
        USING (config_key = 'onecore_ai_controls')
    """)
    op.execute("""
        CREATE POLICY tenant_ai_access_member_read
        ON public.tenant_entitlements FOR SELECT
        USING (
          entitlement_key = 'onecore_ai_access'
          AND EXISTS (
            SELECT 1 FROM public.memberships m
            JOIN public.organizations o ON o.id = m.organization_id
            WHERE m.organization_id = tenant_entitlements.organization_id
              AND m.user_id = NULLIF(current_setting('app.user_id', true), '')::integer
              AND m.is_active = true AND o.is_active = true
          )
        )
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS tenant_ai_access_member_read ON public.tenant_entitlements")
        op.execute("DROP POLICY IF EXISTS platform_ai_controls_public_read ON public.platform_global_configs")
