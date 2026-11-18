"""Merge the OneCore AI, invitation-security and website migration heads.

Revision ID: 0093_merge_onecore_release_heads
Revises: 0092_ai_agent_execution_and_support_ai, 0091_invitation_token_lock_policy, 0091_merge_website_and_invitation_heads
"""
revision = "0093_merge_onecore_release_heads"
down_revision = (
    "0092_ai_agent_execution_and_support_ai",
    "0091_invitation_token_lock_policy",
    "0091_merge_website_and_invitation_heads",
)
branch_labels = None
depends_on = None


def upgrade():
    # All schema changes are owned by the parent revisions. This revision
    # deliberately converges their independent histories into one Alembic head.
    pass


def downgrade():
    # A merge revision owns no schema objects; downgrade follows parent heads.
    pass
