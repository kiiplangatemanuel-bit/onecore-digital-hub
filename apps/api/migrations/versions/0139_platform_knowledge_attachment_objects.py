"""Add private object-storage keys for platform knowledge attachments.

Revision ID: 0139_platform_knowledge_attachment_objects
Revises: 0138_knowledge_developer_audience
"""
import sqlalchemy as sa
from alembic import op

revision = "0139_platform_knowledge_attachment_objects"
down_revision = "0138_knowledge_developer_audience"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("knowledge_article_attachments") as batch:
            batch.add_column(sa.Column("object_key", sa.String(512), nullable=True))
            batch.create_unique_constraint("uq_knowledge_article_attachment_object_key", ["object_key"])
        return
    op.add_column("knowledge_article_attachments", sa.Column("object_key", sa.String(512), nullable=True))
    op.create_unique_constraint("uq_knowledge_article_attachment_object_key",
                                "knowledge_article_attachments", ["object_key"])


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("knowledge_article_attachments") as batch:
            batch.drop_constraint("uq_knowledge_article_attachment_object_key", type_="unique")
            batch.drop_column("object_key")
        return
    op.drop_constraint("uq_knowledge_article_attachment_object_key",
                       "knowledge_article_attachments", type_="unique")
    op.drop_column("knowledge_article_attachments", "object_key")
