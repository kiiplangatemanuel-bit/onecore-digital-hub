"""Add a separately permissioned developer knowledge audience.

Revision ID: 0138_knowledge_developer_audience
Revises: 0137_knowledge_article_lifecycle
"""
from alembic import op
import sqlalchemy as sa

revision = "0138_knowledge_developer_audience"
down_revision = "0137_knowledge_article_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("knowledge_base_articles") as batch:
            batch.drop_constraint("ck_kb_article_audience", type_="check")
            batch.create_check_constraint(
                "ck_kb_article_audience",
                "audience IN ('platform_internal','platform_public','organization','developer')",
            )
        return
    if bind.dialect.name != "postgresql":
        return
    op.drop_constraint("ck_kb_article_audience", "knowledge_base_articles", type_="check")
    op.create_check_constraint(
        "ck_kb_article_audience", "knowledge_base_articles",
        "audience IN ('platform_internal','platform_public','organization','developer')",
    )
    op.execute("DROP POLICY IF EXISTS kb_article_select ON knowledge_base_articles")
    op.execute("""
        CREATE POLICY kb_article_select ON knowledge_base_articles FOR SELECT USING (
            (audience IN ('platform_internal','platform_public','developer') AND EXISTS (
                SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                  AND u.platform_role = 'root_superadmin'
            ))
            OR (audience = 'platform_public' AND status = 'published')
            OR (audience = 'developer' AND status = 'published' AND EXISTS (
                SELECT 1 FROM memberships m
                WHERE m.user_id::text = current_setting('app.user_id', true)
                  AND m.is_active = true AND m.role = 'developer'
            ))
            OR (organization_id IS NOT NULL AND organization_id::text = current_setting('app.organization_id', true)
                AND status = 'published')
            OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                    AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true AND m.role = 'org_admin'))
        )
    """)
    op.execute("DROP POLICY IF EXISTS kb_article_insert ON knowledge_base_articles")
    op.execute("""
        CREATE POLICY kb_article_insert ON knowledge_base_articles FOR INSERT WITH CHECK (
            (audience IN ('platform_internal','platform_public','developer') AND organization_id IS NULL
                AND EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin'))
            OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                    AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                    AND m.role IN ('org_admin','hr_admin')))
        )
    """)
    op.execute("DROP POLICY IF EXISTS kb_article_update ON knowledge_base_articles")
    op.execute("""
        CREATE POLICY kb_article_update ON knowledge_base_articles FOR UPDATE
        USING (
            (audience IN ('platform_internal','platform_public','developer') AND EXISTS (
                SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                AND u.platform_role = 'root_superadmin'))
            OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                    AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                    AND m.role = 'org_admin'))
        )
        WITH CHECK (
            (audience IN ('platform_internal','platform_public','developer') AND organization_id IS NULL
                AND EXISTS (SELECT 1 FROM users u WHERE u.id::text = current_setting('app.user_id', true)
                    AND u.platform_role = 'root_superadmin'))
            OR (audience = 'organization' AND organization_id::text = current_setting('app.organization_id', true)
                AND EXISTS (SELECT 1 FROM memberships m WHERE m.user_id::text = current_setting('app.user_id', true)
                    AND m.organization_id = knowledge_base_articles.organization_id AND m.is_active = true
                    AND m.role = 'org_admin'))
        )
    """)
    for table in ("knowledge_article_versions", "knowledge_article_sources",
                  "knowledge_article_attachments", "knowledge_article_feedback",
                  "knowledge_article_approvals"):
        op.execute(f"""
            CREATE POLICY {table}_developer_read ON {table} FOR SELECT USING (
                EXISTS (
                    SELECT 1 FROM knowledge_base_articles a
                    JOIN memberships m ON m.role = 'developer'
                      AND m.user_id::text = current_setting('app.user_id', true)
                      AND m.is_active = true
                    WHERE a.id = {table}.article_id AND a.audience = 'developer'
                      AND a.status = 'published'
                )
            )
        """)
        op.execute(f"""
            CREATE POLICY {table}_developer_root_write ON {table} FOR ALL USING (
                EXISTS (SELECT 1 FROM users u
                    WHERE u.id::text = current_setting('app.user_id', true)
                      AND u.platform_role = 'root_superadmin')
                AND EXISTS (SELECT 1 FROM knowledge_base_articles a
                    WHERE a.id = {table}.article_id AND a.audience = 'developer')
            ) WITH CHECK (
                EXISTS (SELECT 1 FROM users u
                    WHERE u.id::text = current_setting('app.user_id', true)
                      AND u.platform_role = 'root_superadmin')
                AND EXISTS (SELECT 1 FROM knowledge_base_articles a
                    WHERE a.id = {table}.article_id AND a.audience = 'developer')
            )
        """)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table("knowledge_base_articles") as batch:
            batch.drop_constraint("ck_kb_article_audience", type_="check")
            batch.create_check_constraint(
                "ck_kb_article_audience",
                "audience IN ('platform_internal','platform_public','organization')",
            )
        return
    if bind.dialect.name != "postgresql":
        return
    for table in ("knowledge_article_versions", "knowledge_article_sources",
                  "knowledge_article_attachments", "knowledge_article_feedback",
                  "knowledge_article_approvals"):
        op.execute(f"DROP POLICY IF EXISTS {table}_developer_root_write ON {table}")
        op.execute(f"DROP POLICY IF EXISTS {table}_developer_read ON {table}")
    op.drop_constraint("ck_kb_article_audience", "knowledge_base_articles", type_="check")
    op.create_check_constraint(
        "ck_kb_article_audience", "knowledge_base_articles",
        "audience IN ('platform_internal','platform_public','organization')",
    )
