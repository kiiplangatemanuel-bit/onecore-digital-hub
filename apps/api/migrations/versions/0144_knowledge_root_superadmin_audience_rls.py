"""Allow Root Superadmin to review every knowledge audience without changing tenant scope.

Revision ID: 0144_knowledge_root_superadmin_audience_rls
Revises: 0143_public_homepage_image_read
"""
from alembic import op

revision = "0144_knowledge_root_superadmin_audience_rls"
down_revision = "0143_public_homepage_image_read"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP POLICY IF EXISTS kb_article_root_superadmin_all ON public.knowledge_base_articles")
    op.execute("""
        CREATE POLICY kb_article_root_superadmin_all
        ON public.knowledge_base_articles FOR ALL TO public
        USING (
            EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id::text = current_setting('app.user_id', true)
                  AND u.platform_role = 'root_superadmin'
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id::text = current_setting('app.user_id', true)
                  AND u.platform_role = 'root_superadmin'
            )
        )
    """)
    for table in (
        "knowledge_article_approvals",
        "knowledge_article_versions",
        "knowledge_article_sources",
        "knowledge_article_attachments",
    ):
        op.execute(f"DROP POLICY IF EXISTS {table}_root_superadmin_all ON public.{table}")
        op.execute(f"""
            CREATE POLICY {table}_root_superadmin_all
            ON public.{table} FOR ALL TO public
            USING (
                EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id::text = current_setting('app.user_id', true)
                      AND u.platform_role = 'root_superadmin'
                )
                AND EXISTS (
                    SELECT 1 FROM public.knowledge_base_articles a
                    WHERE a.id = {table}.article_id
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM public.users u
                    WHERE u.id::text = current_setting('app.user_id', true)
                      AND u.platform_role = 'root_superadmin'
                )
                AND EXISTS (
                    SELECT 1 FROM public.knowledge_base_articles a
                    WHERE a.id = {table}.article_id
                )
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in (
        "knowledge_article_approvals",
        "knowledge_article_versions",
        "knowledge_article_sources",
        "knowledge_article_attachments",
    ):
        op.execute(f"DROP POLICY IF EXISTS {table}_root_superadmin_all ON public.{table}")
    op.execute("DROP POLICY IF EXISTS kb_article_root_superadmin_all ON public.knowledge_base_articles")
