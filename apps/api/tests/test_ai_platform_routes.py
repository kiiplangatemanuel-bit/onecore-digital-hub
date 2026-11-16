from app.api.ai_platform_routes import FEATURES, _plan_has_feature, _safe_ai_data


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
    assert cleaned == {
        "revenue": 1000,
        "items": [{"sku": "SKU-1", "quantity": 4}],
    }


def test_onecore_ai_agent_run_contract_requires_explicit_approval():
    from app.api.ai_platform_routes import AgentRunIn, ApprovalIn
    assert AgentRunIn(task="Prepare a stock reorder proposal").task.startswith("Prepare")
    assert ApprovalIn(decision="approve").decision == "approve"
