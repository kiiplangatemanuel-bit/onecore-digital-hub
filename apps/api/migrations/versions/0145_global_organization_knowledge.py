"""Allow tenant members to read published global organization manuals.

Revision ID: 0145_global_organization_knowledge
Revises: 0144_knowledge_root_superadmin_audience_rls
"""
from alembic import op
from sqlalchemy import text

revision = "0145_global_organization_knowledge"
down_revision = "0144_knowledge_root_superadmin_audience_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        return

    # Organization audience articles may be global templates (NULL tenant) or
    # private tenant articles. Other audiences remain platform-wide with NULL tenant.
    op.drop_constraint("ck_kb_article_audience_tenant", "knowledge_base_articles", type_="check")
    op.create_check_constraint(
        "ck_kb_article_audience_tenant", "knowledge_base_articles",
        "(audience = 'organization') OR (organization_id IS NULL)",
    )

    # A shared manual has audience='organization' and organization_id IS NULL.
    # It is readable only when the caller has an active membership in the
    # current tenant context. Existing tenant-owned article policies remain
    # unchanged and continue to isolate private drafts and attachments.
    op.execute("""
        CREATE POLICY kb_article_global_org_select
        ON knowledge_base_articles FOR SELECT
        USING (
            audience = 'organization'
            AND organization_id IS NULL
            AND status = 'published'
            AND EXISTS (
                SELECT 1 FROM memberships m
                WHERE m.user_id::text = current_setting('app.user_id', true)
                  AND m.organization_id::text = current_setting('app.organization_id', true)
                  AND m.is_active = true
            )
        )
    """)

    for table, fk in (
        ("knowledge_article_versions", "article_id"),
        ("knowledge_article_sources", "article_id"),
        ("knowledge_article_attachments", "article_id"),
    ):
        op.execute(f"""
            CREATE POLICY {table}_global_org_select
            ON {table} FOR SELECT
            USING (
                EXISTS (
                    SELECT 1
                    FROM knowledge_base_articles a
                    WHERE a.id = {table}.{fk}
                      AND a.audience = 'organization'
                      AND a.organization_id IS NULL
                      AND a.status = 'published'
                      AND EXISTS (
                          SELECT 1 FROM memberships m
                          WHERE m.user_id::text = current_setting('app.user_id', true)
                            AND m.organization_id::text = current_setting('app.organization_id', true)
                            AND m.is_active = true
                      )
                )
            )
        """)


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        return
    global_templates = op.get_bind().execute(text(
        "SELECT count(*) FROM knowledge_base_articles "
        "WHERE audience = 'organization' AND organization_id IS NULL"
    )).scalar_one()
    if global_templates:
        raise RuntimeError("Cannot downgrade while global organization knowledge templates exist; re-scope or export them first.")
    op.execute("DROP POLICY IF EXISTS knowledge_article_attachments_global_org_select ON knowledge_article_attachments")
    op.execute("DROP POLICY IF EXISTS knowledge_article_sources_global_org_select ON knowledge_article_sources")
    op.execute("DROP POLICY IF EXISTS knowledge_article_versions_global_org_select ON knowledge_article_versions")
    op.execute("DROP POLICY IF EXISTS kb_article_global_org_select ON knowledge_base_articles")
    op.drop_constraint("ck_kb_article_audience_tenant", "knowledge_base_articles", type_="check")
    op.create_check_constraint(
        "ck_kb_article_audience_tenant", "knowledge_base_articles",
        "(audience = 'organization' AND organization_id IS NOT NULL) OR "
        "(audience <> 'organization' AND organization_id IS NULL)",
    )
