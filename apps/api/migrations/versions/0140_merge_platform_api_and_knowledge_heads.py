"""Join the platform API administration and Knowledge Base migration branches.

This merge revision has no schema operations; its parents retain their own
upgrade and downgrade behavior.
"""

revision = "0140_merge_platform_api_and_knowledge_heads"
down_revision = (
    "0138_platform_developer_api_admin_rls",
    "0139_platform_knowledge_attachment_objects",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
