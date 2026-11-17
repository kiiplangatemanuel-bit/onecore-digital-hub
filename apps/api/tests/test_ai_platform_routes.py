from types import SimpleNamespace

from app.api.ai_platform_routes import (
    FEATURES, AgentRunIn, ApprovalIn, _normalise_agent_proposal,
    _plan_has_feature, _safe_ai_data, _worker_token_valid, _retrieve_ai_knowledge,
)


def test_onecore_ai_feature_catalog_is_complete():
    assert set(FEATURES) == {
        "ai_assistant", "ai_business_intelligence", "ai_agents",
        "ai_customer_support", "ai_document_intelligence",
        "ai_superadmin", "ai_api_integrations",
    }


def test_onecore_ai_feature_entitlements_support_product_and_module_plans():
    assert _plan_has_feature({"products": ["onecore-ai"]}, "ai_agents")
    assert _plan_has_feature({"modules": ["ai"]}, "ai_business_intelligence")
    assert _plan_has_feature({"modules": ["ai_agents"]}, "ai_agents")
    assert not _plan_has_feature({"modules": ["crm"]}, "ai_agents")
    assert _plan_has_feature({"modules": "*"}, "ai_agents")


def test_ai_context_redacts_personal_identifiers_and_secrets():
    cleaned = _safe_ai_data({
        "revenue": 1000,
        "email": "customer@example.com",
        "phone_number": "+254700000000",
        "api_secret": "do-not-send",
        "items": [{"sku": "SKU-1", "quantity": 4, "password_hash": "secret"}],
    })
    assert cleaned == {"revenue": 1000, "items": [{"sku": "SKU-1", "quantity": 4}]}


def test_agent_proposal_only_accepts_allowlisted_actions_within_agent_scope():
    raw = '{"summary":"Follow up","actions":[' \
          '{"operation":"crm.create_activity","payload":{"lead_id":42,"subject":"Call prospect"}},' \
          '{"operation":"support.update_ticket","payload":{"ticket_number":"OCS-1","status":"resolved"}},' \
          '{"operation":"finance.transfer_funds","payload":{"amount":1000}},' \
          '{"operation":"workflow.start","payload":{"definition_id":12,"module_key":"procurement","title":"Approve purchase request"}}]}'
    summary, actions = _normalise_agent_proposal(raw, ["crm", "workflows"])
    assert summary == "Follow up"
    assert len(actions) == 2
    assert {item["operation"] for item in actions} == {"crm.create_activity", "workflow.start"}


def test_agent_proposal_rejects_actions_outside_scope_and_malformed_json():
    _, actions = _normalise_agent_proposal(
        '{"summary":"x","actions":[{"operation":"support.create_ticket","payload":{"subject":"Help"}}]}',
        ["crm"],
    )
    assert actions == []
    _, malformed = _normalise_agent_proposal("not json", ["crm", "support"])
    assert malformed == []


def test_ai_worker_requires_matching_server_side_token(monkeypatch):
    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "test-worker-secret")
    assert _worker_token_valid(SimpleNamespace(headers={"x-onecore-ai-worker-token": "test-worker-secret"}))
    assert not _worker_token_valid(SimpleNamespace(headers={"x-onecore-ai-worker-token": "wrong"}))
    monkeypatch.delenv("ONECORE_AI_WORKER_TOKEN")
    assert not _worker_token_valid(SimpleNamespace(headers={"x-onecore-ai-worker-token": "test-worker-secret"}))


def test_agent_contract_requires_explicit_approval():
    assert AgentRunIn(task="Prepare a stock reorder proposal").task.startswith("Prepare")
    assert ApprovalIn(decision="approve").decision == "approve"
    assert ApprovalIn(decision="reject").decision == "reject"


def test_organisation_knowledge_retrieval_is_module_scoped_and_uses_relevant_entries():
    class Query:
        def __init__(self, rows):
            self.rows = rows
        def filter_by(self, **kwargs):
            assert kwargs["organization_id"] == 7
            return self
        def order_by(self, *_args):
            return self
        def limit(self, _count):
            return self
        def all(self):
            return self.rows

    class DB:
        def query(self, _model):
            return Query([
                SimpleNamespace(id=1, data={"status":"active","title":"CRM follow-up policy",
                    "module_key":"crm","tags":["sales"],"content":"Call new leads within two working days."}),
                SimpleNamespace(id=2, data={"status":"active","title":"Support escalation",
                    "module_key":"support","tags":["helpdesk"],"content":"Escalate unresolved tickets to support lead."}),
                SimpleNamespace(id=3, data={"status":"archived","title":"Old CRM procedure",
                    "module_key":"crm","tags":[],"content":"Do not use this obsolete procedure."}),
            ])

    results = _retrieve_ai_knowledge(DB(), 7, "How should CRM leads be followed up?", ["crm"])
    assert len(results) == 1
    assert results[0]["title"] == "CRM follow-up policy"


def test_agent_proposal_drops_actions_with_invalid_required_fields():
    raw = '{"summary":"Do work","actions":[' \
          '{"operation":"crm.create_activity","payload":{"lead_id":4,"subject":""}},' \
          '{"operation":"support.create_ticket","payload":{"subject":"Help","message":"Short"}},' \
          '{"operation":"support.update_ticket","payload":{"ticket_number":"OCS-2","status":"unknown"}}]}'
    _, actions = _normalise_agent_proposal(raw, ["crm", "support"])
    assert actions == []


def test_ai_agent_execution_gate_defaults_to_disabled_and_requires_explicit_enable(monkeypatch):
    from app.api.ai_platform_routes import _agent_execution_enabled
    monkeypatch.delenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", raising=False)
    assert not _agent_execution_enabled()
    monkeypatch.setenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", "false")
    assert not _agent_execution_enabled()
    monkeypatch.setenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", "true")
    assert _agent_execution_enabled()


def test_openai_api_key_and_onecore_provider_environment_aliases_are_supported(monkeypatch):
    from app.core.config import Settings
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder-secret")
    monkeypatch.setenv("ONECORE_AI_PROVIDER", "openai")
    settings = Settings(_env_file=None)
    assert settings.ai_api_key == "test-only-placeholder-secret"
    assert settings.ai_provider == "openai"


def test_ai_worker_tick_route_is_bound_to_authenticated_worker_handler(monkeypatch):
    from app.api.ai_platform_routes import router, run_ai_agent_worker_once
    from fastapi import HTTPException
    route = next(
        item for item in router.routes
        if getattr(item, "path", None) == "/api/v1/ai-platform/internal/worker/run-once"
    )
    assert route.endpoint is run_ai_agent_worker_once
    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "test-worker-secret")
    monkeypatch.setenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", "false")
    request = SimpleNamespace(headers={"x-onecore-ai-worker-token": "test-worker-secret"})
    assert run_ai_agent_worker_once(request, db=None) == {"processed": False, "disabled": True}
    request.headers = {"x-onecore-ai-worker-token": "wrong"}
    try:
        run_ai_agent_worker_once(request, db=None)
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("Invalid worker token must be rejected")


def test_openai_api_key_environment_alias_is_supported(monkeypatch):
    from app.core.config import Settings
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder-secret")
    assert Settings(_env_file=None).ai_api_key == "test-only-placeholder-secret"


def test_ai_worker_sets_cross_tenant_rls_context_only_after_token_validation(monkeypatch):
    from app.api.ai_platform_routes import run_ai_agent_worker_once
    from fastapi import HTTPException

    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "trusted-worker-token")
    monkeypatch.setenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", "true")

    class EmptyQueue:
        def filter(self, *_args):
            return self
        def order_by(self, *_args):
            return self
        def with_for_update(self, **_kwargs):
            return self
        def first(self):
            return None

    class DB:
        def __init__(self):
            self.statements = []
        def execute(self, statement):
            self.statements.append(str(statement))
        def query(self, _model):
            return EmptyQueue()

    db = DB()
    with __import__("pytest").raises(HTTPException) as denied:
        run_ai_agent_worker_once(
            SimpleNamespace(headers={"x-onecore-ai-worker-token": "invalid"}), db
        )
    assert denied.value.status_code == 404
    assert db.statements == []

    result = run_ai_agent_worker_once(
        SimpleNamespace(headers={"x-onecore-ai-worker-token": "trusted-worker-token"}), db
    )
    assert result == {"processed": False}
    assert len(db.statements) == 1
    assert "app.ai_worker" in db.statements[0]


def test_ai_agent_job_rls_migration_refuses_permissive_downgrade():
    from pathlib import Path
    migration = Path(__file__).parents[1] / "migrations" / "versions" / "0094_ai_agent_job_tenant_rls.py"
    source = migration.read_text(encoding="utf-8")
    assert 'down_revision = "0093_merge_onecore_release_heads"' in source
    downgrade = source.split("def downgrade():", 1)[1]
    assert "RuntimeError" in downgrade
    assert "USING (true)" not in downgrade
    assert "WITH CHECK (true)" not in downgrade

def test_ai_worker_internal_routes_share_authenticated_handler():
    from app.api.ai_platform_routes import router, run_ai_agent_worker_once

    paths = {
        route.path: route.endpoint
        for route in router.routes
        if getattr(route, "path", None) in {
            "/api/v1/ai-platform/internal/worker/run-once",
            "/api/v1/ai-platform/internal/agent-worker/tick",
        }
    }
    assert paths == {
        "/api/v1/ai-platform/internal/worker/run-once": run_ai_agent_worker_once,
        "/api/v1/ai-platform/internal/agent-worker/tick": run_ai_agent_worker_once,
    }
