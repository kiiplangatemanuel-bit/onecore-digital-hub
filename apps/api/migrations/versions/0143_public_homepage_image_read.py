"""Allow public API reads of only the published homepage hero image metadata.

Revision ID: 0143_public_homepage_image_read
Revises: 0142_superadmin_maintenance_no_approval
"""
from alembic import op

revision = "0143_public_homepage_image_read"
down_revision = "0142_superadmin_maintenance_no_approval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        CREATE POLICY platform_public_homepage_image_read
        ON public.platform_global_configs FOR SELECT
        USING (config_key = 'public_homepage_hero_image' AND is_current = true)
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS platform_public_homepage_image_read ON public.platform_global_configs")
