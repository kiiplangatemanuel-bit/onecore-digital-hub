from types import SimpleNamespace

from app.api import knowledge_base_routes as kb


def test_keyword_search_ranks_title_and_tags_above_body():
    title = SimpleNamespace(id=1, title="Payroll setup", summary="", tags=["payroll"], content="Generic text", category="hr", audience="organization", organization_id=7, status="published", published_at=None, updated_at=None)
    body = SimpleNamespace(id=2, title="General guide", summary="", tags=[], content="Payroll information appears in this long body", category="general", audience="platform_public", organization_id=None, status="published", published_at=None, updated_at=None)
    ranked = kb._rank([body, title], "payroll")
    assert [row.id for _, row in ranked] == [1, 2]


def test_ai_search_can_only_reorder_supplied_authorized_article_ids(monkeypatch):
    candidates = [
        {"id": 11, "title": "Payroll guide", "summary": "", "category": "hr", "tags": []},
        {"id": 12, "title": "Inventory guide", "summary": "", "category": "inventory", "tags": []},
    ]
    monkeypatch.setattr(kb, "_configured_providers", lambda: [{"name": "test"}])
    monkeypatch.setattr(kb, "_provider_chat", lambda provider, messages: (
        '{"ranked_ids":[12,999,11],"reason":"Matched the selected phrase"}', {}
    ))
    result, reason = kb._ai_order("guide", candidates)
    assert [row["id"] for row in result] == [12, 11]
    assert "Matched" in reason


def test_ai_search_falls_back_to_keyword_order_when_provider_unavailable(monkeypatch):
    monkeypatch.setattr(kb, "_configured_providers", lambda: [])
    assert kb._ai_order("anything", [{"id": 1, "title": "A"}]) is None


def test_platform_knowledge_routes_are_root_guarded():
    routes = {route.path: route for route in kb.router.routes}
    for path in ("/api/v1/knowledge-base/platform/search",
                 "/api/v1/knowledge-base/platform/search/ai",
                 "/api/v1/knowledge-base/platform/articles"):
        route = routes[path]
        dependency_names = {getattr(dep.call, "__name__", "") for dep in route.dependant.dependencies}
        assert "require_root_superadmin" in dependency_names


def test_tenant_article_mutations_are_membership_scoped():
    routes = {route.path: route for route in kb.router.routes}
    for path in ("/api/v1/knowledge-base/organization/articles",
                 "/api/v1/knowledge-base/organization/articles/{article_id}",
                 "/api/v1/knowledge-base/search",
                 "/api/v1/knowledge-base/search/ai"):
        route = routes[path]
        dependency_names = {getattr(dep.call, "__name__", "") for dep in route.dependant.dependencies}
        assert "active_membership" in dependency_names
