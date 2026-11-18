"""Merge the independent invitation and website catalogue migrations.

Revision ID: 0091_merge_website_and_invitation_heads
Revises: 0090_invitation_token_lookup, 0090_white_label_website_module
"""
revision = "0091_merge_website_and_invitation_heads"
down_revision = ("0090_invitation_token_lookup", "0090_white_label_website_module")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
