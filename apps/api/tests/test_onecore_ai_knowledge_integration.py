from app.api import ai_routes, knowledge_base_routes


def test_repository_and_hosting_assistance_routes_require_active_membership():
    routes = {route.path: route for route in ai_routes.router.routes}
    for path in ("/api/v1/ai/repository/search", "/api/v1/ai/hosting/diagnose"):
        route = routes[path]
        dependencies = {getattr(dep.call, "__name__", "") for dep in route.dependant.dependencies}
        assert "active_membership" in dependencies
        assert "current_user" in dependencies


def test_platform_correction_submission_and_approval_are_root_superadmin_guarded():
    routes = {route.path: route for route in knowledge_base_routes.router.routes}
    for path in ("/api/v1/knowledge-base/platform/corrections",
                 "/api/v1/knowledge-base/platform/corrections/{article_id}/approve"):
        route = routes[path]
        dependencies = {getattr(dep.call, "__name__", "") for dep in route.dependant.dependencies}
        assert "require_root_superadmin" in dependencies


def test_platform_correction_approval_requires_a_different_reviewer():
    import inspect
    source = inspect.getsource(knowledge_base_routes.approve_platform_correction)
    assert "row.created_by == user.id" in source
    assert "A different Root Superadmin" in source


def test_ai_chat_uses_repository_and_approved_platform_knowledge():
    import inspect
    source = inspect.getsource(ai_routes.chat)
    assert "retrieve_repository_knowledge" in source
    assert "_retrieve_approved_platform_knowledge" in source
    assert '"sources"' in source



def test_ai_platform_knowledge_retrieval_includes_developer_docs_only_for_authorized_members():
    import inspect
    source = inspect.getsource(ai_routes._retrieve_approved_platform_knowledge)
    assert 'audiences.append("developer")' in source
    assert 'has_effective_permission(db, membership, "developer", "read")' in source
