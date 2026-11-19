"""Create tenant-isolated OneCore knowledge base articles."""
from alembic import op
import sqlalchemy as sa

revision = "0135_onecore_knowledge_base"
down_revision = "0134_merge_support_runtime_grant_heads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_base_articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("audience", sa.String(24), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("summary", sa.String(500), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(80), nullable=False, server_default="general"),
        sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("audience IN ('platform_internal','platform_public','organization')", name="ck_kb_article_audience"),
        sa.CheckConstraint("(audience = 'organization' AND organization_id IS NOT NULL) OR (audience <> 'organization' AND organization_id IS NULL)", name="ck_kb_article_audience_tenant"),
    )
    op.create_index("ix_knowledge_base_articles_organization_id", "knowledge_base_articles", ["organization_id"])
    op.create_index("ix_knowledge_base_articles_audience", "knowledge_base_articles", ["audience"])
    op.create_index("ix_knowledge_base_articles_category", "knowledge_base_articles", ["category"])
    op.create_index("ix_knowledge_base_articles_status", "knowledge_base_articles", ["status"])
    op.create_index("ix_kb_article_org_status", "knowledge_base_articles", ["organization_id", "status"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE knowledge_base_articles ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE knowledge_base_articles FORCE ROW LEVEL SECURITY")
        if op.get_bind().execute(sa.text("SELECT 1 FROM pg_roles WHERE rolname = 'onecore_api'")).first():
            op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON knowledge_base_articles TO onecore_api")
            op.execute("GRANT USAGE, SELECT ON SEQUENCE knowledge_base_articles_id_seq TO onecore_api")
        op.execute("""
            CREATE POLICY kb_article_select ON knowledge_base_articles FOR SELECT USING (
                (audience IN ('platform_internal','platform_public') AND EXISTS (
                    SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin'
                ))
                OR (audience = 'platform_public' AND status = 'published')
                OR (organization_id IS NOT NULL AND organization_id::text = current_setting('app.organization_id', true)
                    AND status = 'published')
                OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                    AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                        AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true AND m.role = 'org_admin'))
                OR (audience = 'platform_internal' AND EXISTS (
                    SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin'
                ))
                OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                    AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                        AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true AND knowledge_base_articles.status = 'published'))
            )
        """)
        op.execute("""
            CREATE POLICY kb_article_insert ON knowledge_base_articles FOR INSERT WITH CHECK (
                (audience IN ('platform_internal','platform_public') AND organization_id IS NULL
                    AND EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                        AND u.platform_role = 'root_superadmin'))
                OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                    AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                        AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                        AND m.role IN ('org_admin','hr_admin')))
            )
        """)
        op.execute("""
            CREATE POLICY kb_article_update ON knowledge_base_articles FOR UPDATE
            USING (
                (audience IN ('platform_internal','platform_public') AND EXISTS (
                    SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin'))
                OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                    AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                        AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                        AND m.role = 'org_admin'))
            )
            WITH CHECK (
                (audience IN ('platform_internal','platform_public') AND organization_id IS NULL
                    AND EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                        AND u.platform_role = 'root_superadmin'))
                OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                    AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                        AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                        AND m.role = 'org_admin'))
            )
        """)
        op.execute("""
            CREATE POLICY kb_article_delete ON knowledge_base_articles FOR DELETE USING (
                (audience IN ('platform_internal','platform_public') AND EXISTS (
                    SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin'))
                OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                    AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                        AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                        AND m.role = 'org_admin'))
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP POLICY IF EXISTS kb_article_delete ON knowledge_base_articles")
        op.execute("DROP POLICY IF EXISTS kb_article_update ON knowledge_base_articles")
        op.execute("DROP POLICY IF EXISTS kb_article_insert ON knowledge_base_articles")
        op.execute("DROP POLICY IF EXISTS kb_article_select ON knowledge_base_articles")
    op.drop_table("knowledge_base_articles")
