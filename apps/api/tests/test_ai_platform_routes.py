from types import SimpleNamespace

from app.api.ai_platform_routes import (
    FEATURES, AgentRunIn, ApprovalIn, _normalise_agent_proposal,
    _plan_has_feature, _safe_ai_data, _worker_token_valid,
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
