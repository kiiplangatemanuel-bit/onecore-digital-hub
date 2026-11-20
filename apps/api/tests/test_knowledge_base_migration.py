from pathlib import Path


def test_knowledge_base_migration_is_additive_and_has_tenant_rls():
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0135_onecore_knowledge_base.py"
    source = migration.read_text()
    assert 'revision = "0135_onecore_knowledge_base"' in source
    assert 'down_revision = "0136_ai_usage_control_read_policies"' in source
    assert "ENABLE ROW LEVEL SECURITY" in source
    assert "FORCE ROW LEVEL SECURITY" in source
    assert "kb_article_select" in source
    assert "kb_article_insert" in source
    assert "kb_article_update" in source
    assert "kb_article_delete" in source
    assert "platform_internal" in source and "platform_public" in source
    assert "current_setting('app.organization_id', true)" in source


def test_knowledge_base_router_is_registered():
    main = (Path(__file__).parents[1] / "app" / "main.py").read_text()
    assert "from app.api.knowledge_base_routes import router as knowledge_base_router" in main
    assert "app.include_router(knowledge_base_router)" in main


def test_organisation_drafts_are_not_listed_to_regular_members():
    routes = (Path(__file__).parents[1] / "app" / "api" / "knowledge_base_routes.py").read_text()
    assert 'if membership.role != "org_admin":' in routes
    assert 'query = query.filter(KnowledgeBaseArticle.status == "published")' in routes
    assert 'if membership.role != "org_admin":\n        raise HTTPException(403' in routes
