"""Add immutable knowledge history, sources, attachments, feedback and approvals.

Revision ID: 0137_knowledge_article_lifecycle
Revises: 0135_onecore_knowledge_base
"""
from alembic import op
import sqlalchemy as sa

revision = "0137_knowledge_article_lifecycle"
down_revision = "0135_onecore_knowledge_base"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_article_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("knowledge_base_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("change_note", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("article_id", "version_number", name="uq_knowledge_article_version"),
    )
    op.create_index("ix_knowledge_article_versions_article_id", "knowledge_article_versions", ["article_id"])

    op.create_table(
        "knowledge_article_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("knowledge_base_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(180), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="url"),
        sa.Column("source_reference", sa.String(1000), nullable=False),
        sa.Column("excerpt", sa.String(2000), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_knowledge_article_sources_article_id", "knowledge_article_sources", ["article_id"])

    op.create_table(
        "knowledge_article_attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("knowledge_base_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("managed_file_id", sa.Integer(), nullable=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("checksum_sha256", sa.String(64), nullable=False, server_default=""),
        sa.Column("scan_status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_knowledge_article_attachments_article_id", "knowledge_article_attachments", ["article_id"])

    op.create_table(
        "knowledge_article_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("knowledge_base_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("article_title", sa.String(180), nullable=False, server_default=""),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(2000), nullable=False, server_default=""),
        sa.Column("evidence_reference", sa.String(1000), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_knowledge_article_feedback_rating"),
    )
    op.create_index("ix_knowledge_article_feedback_article_id", "knowledge_article_feedback", ["article_id"])
    op.create_index("ix_knowledge_article_feedback_organization_id", "knowledge_article_feedback", ["organization_id"])

    op.create_table(
        "knowledge_article_approvals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("knowledge_base_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("submitted_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decision", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("review_note", sa.String(1000), nullable=False, server_default=""),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("decision IN ('pending','approved','rejected')", name="ck_knowledge_article_approval_decision"),
    )
    op.create_index("ix_knowledge_article_approvals_article_id", "knowledge_article_approvals", ["article_id"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        tables = (
            "knowledge_article_versions", "knowledge_article_sources",
            "knowledge_article_attachments", "knowledge_article_feedback",
            "knowledge_article_approvals",
        )
        runtime_role = bind.execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api'")).first()
        for table in tables:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
            if runtime_role:
                op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO onecore_api")
                op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {table}_id_seq TO onecore_api")
            op.execute(f"""
                CREATE POLICY {table}_read ON {table} FOR SELECT USING (
                    EXISTS (
                        SELECT 1 FROM knowledge_base_articles a
                        WHERE a.id = {table}.article_id AND (
                            (a.audience IN ('platform_internal','platform_public')
                                AND EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                                    AND u.platform_role = 'root_superadmin'))
                            OR (a.audience = 'platform_public' AND a.status = 'published')
                            OR (a.audience = 'organization'
                                AND a.organization_id::text = current_setting('app.organization_id', true)
                                AND (a.status = 'published' OR EXISTS (
                                    SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                                      AND m.organization_id = a.organization_id AND m.is_active = true AND m.role = 'org_admin'
                                )))
                        )
                    )
                )
            """)
            op.execute(f"""
                CREATE POLICY {table}_write ON {table} FOR ALL USING (
                    EXISTS (
                        SELECT 1 FROM knowledge_base_articles a
                        WHERE a.id = {table}.article_id AND (
                            (a.audience IN ('platform_internal','platform_public')
                                AND EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                                    AND u.platform_role = 'root_superadmin'))
                            OR (a.audience = 'organization'
                                AND a.organization_id::text = current_setting('app.organization_id', true)
                                AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                                    AND m.organization_id = a.organization_id AND m.is_active = true AND m.role = 'org_admin'))
                        )
                    )
                ) WITH CHECK (
                    EXISTS (SELECT 1 FROM knowledge_base_articles a WHERE a.id = {table}.article_id
                      AND ((a.audience IN ('platform_internal','platform_public') AND EXISTS (
                        SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true) AND u.platform_role = 'root_superadmin'))
                      OR (a.audience = 'organization' AND a.organization_id::text = current_setting('app.organization_id', true)
                        AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                          AND m.organization_id = a.organization_id AND m.is_active = true AND m.role = 'org_admin'))))
                )
            """)
        op.execute("""
            CREATE POLICY knowledge_article_feedback_root_read
            ON knowledge_article_feedback FOR SELECT USING (
                EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin')
            )
        """)
        op.execute("""
            CREATE POLICY knowledge_article_feedback_root_update
            ON knowledge_article_feedback FOR UPDATE USING (
                EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin')
            ) WITH CHECK (
                EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin')
            )
        """)
        op.execute("""
            CREATE POLICY knowledge_article_feedback_member_insert
            ON knowledge_article_feedback FOR INSERT WITH CHECK (
                user_id::text = current_setting('app.user_id', true)
                AND organization_id::text = current_setting('app.organization_id', true)
                AND EXISTS (
                    SELECT 1 FROM knowledge_base_articles a
                    JOIN memberships m ON m.organization_id = a.organization_id
                    WHERE a.id = knowledge_article_feedback.article_id
                      AND a.audience = 'organization' AND a.status = 'published'
                      AND m.user_id::text = current_setting('app.user_id', true)
                      AND m.organization_id = a.organization_id AND m.is_active = true
                )
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS knowledge_article_feedback_member_insert ON knowledge_article_feedback")
        op.execute("DROP POLICY IF EXISTS knowledge_article_feedback_root_update ON knowledge_article_feedback")
        op.execute("DROP POLICY IF EXISTS knowledge_article_feedback_root_read ON knowledge_article_feedback")
        for table in ("knowledge_article_approvals", "knowledge_article_feedback",
                      "knowledge_article_attachments", "knowledge_article_sources",
                      "knowledge_article_versions"):
            op.execute(f"DROP POLICY IF EXISTS {table}_write ON {table}")
            op.execute(f"DROP POLICY IF EXISTS {table}_read ON {table}")
    for table in ("knowledge_article_approvals", "knowledge_article_feedback",
                  "knowledge_article_attachments", "knowledge_article_sources",
                  "knowledge_article_versions"):
        op.drop_table(table)
