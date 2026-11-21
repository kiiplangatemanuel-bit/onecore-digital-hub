from pathlib import Path
from types import SimpleNamespace

from app.api import knowledge_base_routes as kb
from app.api import knowledge_lifecycle_routes as lifecycle


def test_knowledge_lifecycle_routes_are_registered():
    paths = {route.path for route in lifecycle.router.routes}
    assert "/api/v1/knowledge-base/lifecycle/articles/{article_id}/versions" in paths
    assert "/api/v1/knowledge-base/lifecycle/articles/{article_id}/submit" in paths
    assert "/api/v1/knowledge-base/lifecycle/articles/{article_id}/approve" in paths
    assert "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/approve" in paths
    assert "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/publish" in paths
    assert "/api/v1/knowledge-base/lifecycle/platform/articles/bulk-approve" in paths
    assert "/api/v1/knowledge-base/lifecycle/articles/{article_id}/sources" in paths
    assert "/api/v1/knowledge-base/lifecycle/articles/{article_id}/attachments" in paths
    assert "/api/v1/knowledge-base/lifecycle/articles/{article_id}/feedback" in paths
    assert "/api/v1/knowledge-base/lifecycle/platform/feedback" in paths
    assert "/api/v1/knowledge-base/lifecycle/platform/feedback/{feedback_id}" in paths
    assert "/api/v1/knowledge-base/lifecycle/platform/feedback/{feedback_id}/correction" in paths
    assert "/api/v1/knowledge-base/lifecycle/managed-files" in paths
    assert "/api/v1/knowledge-base/lifecycle/public/articles/{article_id}/sources" in paths
    assert "/api/v1/knowledge-base/lifecycle/developer/articles/{article_id}/sources" in paths
    assert "/api/v1/knowledge-base/lifecycle/developer/articles/{article_id}/versions" in paths
    assert "/api/v1/knowledge-base/lifecycle/public/articles/{article_id}/attachments" in paths
    assert "/api/v1/knowledge-base/lifecycle/public/articles/{article_id}/attachments/{attachment_id}/download" in paths
    assert "/api/v1/knowledge-base/lifecycle/developer/articles/{article_id}/attachments" in paths
    assert "/api/v1/knowledge-base/lifecycle/developer/articles/{article_id}/attachments/{attachment_id}/download" in paths


def test_lifecycle_tenant_routes_require_active_membership():
    paths = {route.path: route for route in lifecycle.router.routes}
    for path in (
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/versions",
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/submit",
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/approve",
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/reject",
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/sources",
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/attachments",
        "/api/v1/knowledge-base/lifecycle/articles/{article_id}/feedback",
    ):
        names = {getattr(dep.call, "__name__", "") for dep in paths[path].dependant.dependencies}
        assert "active_membership" in names


def test_platform_lifecycle_routes_are_root_superadmin_guarded():
    paths = {route.path: route for route in lifecycle.router.routes}
    for path in (
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/versions",
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/submit",
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/publish",
        "/api/v1/knowledge-base/lifecycle/platform/articles/bulk-approve",
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/approve",
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/reject",
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/sources",
        "/api/v1/knowledge-base/lifecycle/platform/articles/{article_id}/attachments",
    ):
        names = {getattr(dep.call, "__name__", "") for dep in paths[path].dependant.dependencies}
        assert "require_root_superadmin" in names


def test_root_superadmin_can_publish_without_another_approver():
    source = (Path(__file__).parents[1] / "app" / "api" / "knowledge_lifecycle_routes.py").read_text()
    assert 'def publish_platform_article(' in source
    assert 'def bulk_approve_platform_articles(' in source
    assert 'Published directly by Root Superadmin' in source
    bulk = source[source.index('def bulk_approve_platform_articles('):]
    assert 'approval.submitted_by == user.id' not in bulk
    assert 'status.in_(["draft", "pending_review", "rejected"])' in bulk


def test_platform_article_creation_cannot_submit_for_approval():
    source = (Path(__file__).parents[1] / "app" / "api" / "knowledge_base_routes.py").read_text()
    assert 'Root Superadmin saves platform articles as drafts and publishes directly' in source
    assert 'if payload.status != "draft"' in source


def test_lifecycle_migration_has_rls_and_additive_tables():
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0137_knowledge_article_lifecycle.py"
    source = migration.read_text()
    assert 'revision = "0137_knowledge_article_lifecycle"' in source
    assert 'down_revision = "0135_onecore_knowledge_base"' in source
    for table in ("knowledge_article_versions", "knowledge_article_sources",
                  "knowledge_article_attachments", "knowledge_article_feedback",
                  "knowledge_article_approvals"):
        assert f'"{table}"' in source
    assert 'op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")' in source
    assert 'op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")' in source
    assert "current_setting('app.organization_id', true)" in source
    assert "knowledge_article_feedback_member_insert" in source



def test_combined_and_public_search_routes_exist():
    paths = {route.path for route in kb.router.routes}
    assert "/api/v1/knowledge-base/search/all" in paths
    assert "/api/v1/knowledge-base/platform/search/all" in paths
    assert "/api/v1/knowledge-base/public/search" in paths
    assert "/api/v1/knowledge-base/public/articles/{article_id}" in paths
    assert "/api/v1/knowledge-base/status" in paths
    assert "/api/v1/knowledge-base/platform/status" in paths


def test_developer_audience_is_in_model_and_migration():
    model = (Path(__file__).parents[1] / "app" / "core" / "models.py").read_text()
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0138_knowledge_developer_audience.py").read_text()
    assert "'developer'" in model
    assert "audience = 'developer'" in migration
    assert "m.role = 'developer'" in migration
    assert "developer_root_write" in migration



def test_evidence_correction_requires_submitted_evidence_and_maker_checker():
    source = (Path(__file__).parents[1] / "app" / "api" / "knowledge_lifecycle_routes.py").read_text()
    assert "if not feedback.evidence_reference.strip()" in source
    assert "approval.submitted_by == user.id" in source
    assert "knowledge_base.correction.created_from_feedback" in source


def test_platform_feedback_rls_allows_root_review_without_tenant_scope():
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0137_knowledge_article_lifecycle.py").read_text()
    assert "knowledge_article_feedback_root_read" in migration
    assert "knowledge_article_feedback_root_update" in migration
    assert "u.platform_role = 'root_superadmin'" in migration



def test_platform_attachment_upload_is_scanned_and_private():
    source = (Path(__file__).parents[1] / "app" / "api" / "knowledge_lifecycle_routes.py").read_text()
    assert "_scan(data)" in source
    assert "platform/knowledge/" in source
    assert "generate_presigned_url" in source
    assert "scan_status != \"clean\"" in source


def test_platform_attachment_object_key_migration_is_additive():
    migration = (Path(__file__).parents[1] / "migrations" / "versions" / "0139_platform_knowledge_attachment_objects.py").read_text()
    assert 'revision = "0139_platform_knowledge_attachment_objects"' in migration
    assert 'down_revision = "0138_knowledge_developer_audience"' in migration
    assert 'sa.Column("object_key", sa.String(512), nullable=True)' in migration

def test_approved_knowledge_assistant_and_related_routes_exist():
    paths = {route.path: route for route in kb.router.routes}
    for path in (
        "/api/v1/knowledge-base/public/assistant",
        "/api/v1/knowledge-base/assistant",
        "/api/v1/knowledge-base/platform/assistant",
        "/api/v1/knowledge-base/public/articles/{article_id}/related",
        "/api/v1/knowledge-base/articles/{article_id}/related",
        "/api/v1/knowledge-base/platform/articles/{article_id}/related",
    ):
        assert path in paths
    assert kb.KnowledgeAssistantIn.model_fields["language"].default == "en"
    public_names = {getattr(dep.call, "__name__", "") for dep in paths["/api/v1/knowledge-base/public/assistant"].dependant.dependencies}
    tenant_names = {getattr(dep.call, "__name__", "") for dep in paths["/api/v1/knowledge-base/assistant"].dependant.dependencies}
    platform_names = {getattr(dep.call, "__name__", "") for dep in paths["/api/v1/knowledge-base/platform/assistant"].dependant.dependencies}
    assert "active_membership" not in public_names
    assert "active_membership" in tenant_names
    assert "require_root_superadmin" in platform_names


def test_knowledge_assistant_rejects_uncited_answers():
    import inspect
    source = inspect.getsource(kb._answer_from_approved_articles)
    assert "approved and published" in source
    assert "Do not use general model knowledge" in source
    assert "if not citations" in source
    assert '"abstained": True' in source


def test_global_organization_knowledge_rls_migration_is_additive():
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0145_global_organization_knowledge.py"
    source = migration.read_text()
    assert 'revision = "0145_global_organization_knowledge"' in source
    assert 'down_revision = "0144_knowledge_root_superadmin_audience_rls"' in source
    assert "kb_article_global_org_select" in source
    assert "knowledge_article_attachments_global_org_select" in source
    assert "current_setting('app.organization_id', true)" in source
    assert "m.is_active = true" in source


def test_global_organization_attachment_download_is_registered():
    paths = {route.path: route for route in lifecycle.router.routes}
    path = "/api/v1/knowledge-base/lifecycle/organization/articles/{article_id}/attachments/{attachment_id}/download"
    assert path in paths
    names = {getattr(dep.call, "__name__", "") for dep in paths[path].dependant.dependencies}
    assert "active_membership" in names
    assert "current_user" in names


def test_role_tagged_organization_articles_are_filtered_by_active_membership_role():
    article = SimpleNamespace(audience="organization", tags=["module:hr", "role:employer"])
    employer = SimpleNamespace(role="employer")
    employee = SimpleNamespace(role="employee")
    shared = SimpleNamespace(audience="organization", tags=["module:finance"])
    assert kb._role_visible(article, employer) is True
    assert kb._role_visible(article, employee) is False
    assert kb._role_visible(shared, employee) is True
    assert kb._role_visible(shared, employer) is True


def test_role_all_is_shared_but_public_audience_is_not_restricted_by_org_role_tags():
    shared = SimpleNamespace(audience="organization", tags=["role:all"])
    public = SimpleNamespace(audience="platform_public", tags=["role:employer"])
    employee = SimpleNamespace(role="employee")
    assert kb._role_visible(shared, employee) is True
    assert kb._role_visible(public, employee) is True


def test_superadmin_platform_library_excludes_tenant_owned_articles():
    source = (Path(__file__).parents[1] / "app" / "api" / "knowledge_base_routes.py").read_text()
    assert "def list_platform_articles" in source
    listing = source[source.index("def list_platform_articles"):source.index("def ai_search_platform_knowledge")]
    assert "KnowledgeBaseArticle.organization_id.is_(None)" in listing
    lifecycle = (Path(__file__).parents[1] / "app" / "api" / "knowledge_lifecycle_routes.py").read_text()
    selector = lifecycle[lifecycle.index("def _platform_article"):lifecycle.index("class ReviewIn")]
    assert "KnowledgeBaseArticle.organization_id.is_(None)" in selector
