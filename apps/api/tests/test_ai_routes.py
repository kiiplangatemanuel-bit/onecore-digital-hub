import pytest
from pydantic import ValidationError

from app.api.ai_routes import ChatIn, SUPPORTED_LANGUAGES, _chat_url, _configured_providers


def test_chat_url_supports_openai_compatible_base_urls():
    assert _chat_url("https://provider.example/v1") == "https://provider.example/v1/chat/completions"
    assert _chat_url("https://provider.example/v1/chat/completions") == "https://provider.example/v1/chat/completions"


def test_ai_provider_registry_keeps_disabled_or_incomplete_providers_out(monkeypatch):
    from app.api import ai_routes
    monkeypatch.setattr(ai_routes.settings, "integration_ai_enabled", True)
    monkeypatch.setattr(ai_routes.settings, "ai_base_url", "https://primary.example/v1")
    monkeypatch.setattr(ai_routes.settings, "ai_api_key", "test-secret")
    monkeypatch.setattr(ai_routes.settings, "ai_model", "primary-model")
    monkeypatch.setattr(ai_routes.settings, "integration_ai_fallback_enabled", True)
    monkeypatch.setattr(ai_routes.settings, "ai_fallback_base_url", "")
    monkeypatch.setattr(ai_routes.settings, "ai_fallback_api_key", "fallback-secret")
    monkeypatch.setattr(ai_routes.settings, "ai_fallback_model", "fallback-model")
    providers = _configured_providers()
    assert len(providers) == 1
    assert providers[0]["name"] == "primary"
    assert providers[0]["model"] == "primary-model"
    assert providers[0]["api_key"] == "test-secret"


def test_ai_provider_registry_supports_primary_and_fallback(monkeypatch):
    from app.api import ai_routes
    for key, value in {
        "integration_ai_enabled": True, "ai_base_url": "https://primary.example/v1",
        "ai_api_key": "primary-secret", "ai_model": "primary-model",
        "integration_ai_fallback_enabled": True, "ai_fallback_base_url": "https://backup.example/v1",
        "ai_fallback_api_key": "backup-secret", "ai_fallback_model": "backup-model",
    }.items():
        monkeypatch.setattr(ai_routes.settings, key, value)
    providers = _configured_providers()
    assert [x["name"] for x in providers] == ["primary", "fallback"]


def test_chat_input_limits_prompt_and_restricts_task():
    with pytest.raises(ValidationError):
        ChatIn(prompt="")
    with pytest.raises(ValidationError):
        ChatIn(prompt="hello", task="run_sql")
    with pytest.raises(ValidationError):
        ChatIn(prompt="x" * 20001)
    assert ChatIn(prompt="Habari", language="sw").language == "sw"


def test_supported_language_set_includes_required_african_languages():
    assert {"en", "sw", "fr", "ar", "so", "am", "ha", "yo", "zu", "pt"} <= SUPPORTED_LANGUAGES

from fastapi import HTTPException
from app.api.ai_routes import _extract_upload


def test_ai_file_extraction_supports_text_and_csv():
    assert "quarter, revenue" in _extract_upload("report.csv", b"quarter,revenue\nQ1,100")
    assert "Project notes" in _extract_upload("notes.txt", b"Project notes")


def test_ai_file_extraction_rejects_unknown_and_mismatched_file_types():
    with pytest.raises(HTTPException) as exc:
        _extract_upload("payload.exe", b"hello")
    assert exc.value.status_code == 415
    with pytest.raises(HTTPException) as exc:
        _extract_upload("fake.pdf", b"not a pdf")
    assert exc.value.status_code == 415


def test_ai_file_extraction_enforces_size_and_nonempty_content():
    with pytest.raises(HTTPException) as exc:
        _extract_upload("large.txt", b"x" * (5 * 1024 * 1024 + 1))
    assert exc.value.status_code == 413
    with pytest.raises(HTTPException) as exc:
        _extract_upload("empty.txt", b"   ")
    assert exc.value.status_code == 422


def test_authenticated_ai_chat_route_is_registered_without_exposing_internal_retrieval_helper():
    from app.main import app

    paths = app.openapi()["paths"]
    assert "post" in paths["/api/v1/ai/chat"]
    assert "/api/v1/ai/_retrieve_org_ai_knowledge" not in paths


def test_public_ai_routes_are_registered_without_authentication_dependencies():
    from app.main import app
    from app.api.ai_routes import public_ai_chat

    paths = app.openapi()["paths"]
    assert "get" in paths["/api/v1/ai/public/status"]
    assert "post" in paths["/api/v1/ai/public/chat"]
    from inspect import signature
    assert {"payload", "request", "db", "x_onecore_visitor"} <= set(signature(public_ai_chat).parameters)
    assert "user" not in signature(public_ai_chat).parameters
    assert "membership" not in signature(public_ai_chat).parameters


def test_public_chat_input_is_bounded_and_language_is_normalized_by_handler():
    from app.api.ai_routes import PublicChatIn

    with pytest.raises(ValidationError):
        PublicChatIn(prompt="")
    with pytest.raises(ValidationError):
        PublicChatIn(prompt="x" * 4001)
    assert PublicChatIn(prompt="How do I register?", language="sw").language == "sw"


def test_public_ai_chat_uses_public_rate_limit_and_no_tenant_context(monkeypatch):
    from types import SimpleNamespace
    from app.api import ai_routes

    calls = []
    class Limiter:
        window_seconds = 300
        def allow(self, key):
            calls.append(key)
            return True

    monkeypatch.setattr(ai_routes, "_configured_providers", lambda: [{"name": "test", "model": "test-model"}])
    monkeypatch.setattr(ai_routes, "_provider_chat", lambda provider, messages: ("Hello visitor", {"total_tokens": 2}))
    monkeypatch.setattr(ai_routes, "_reserve_public_ai_message", lambda db, visitor_hash: 1)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(public_write_rate_limiter=Limiter())),
        client=SimpleNamespace(host="203.0.113.10"),
    )
    result = ai_routes.public_ai_chat(ai_routes.PublicChatIn(prompt="Hello"), request, db=object())
    assert result["answer"] == "Hello visitor"
    assert result["messages_remaining"] == 1
    assert ai_routes._verified_public_visitor_id(result["visitor_token"]) is not None
    assert calls == ["onecore-public-ai-chat:203.0.113.10"]


def test_public_ai_visitor_tokens_are_signed_and_tamper_resistant():
    from app.api.ai_routes import _public_visitor_token, _verified_public_visitor_id
    import uuid
    visitor_id = str(uuid.uuid4())
    token = _public_visitor_token(visitor_id)
    assert _verified_public_visitor_id(token) == visitor_id
    assert _verified_public_visitor_id(token + 'x') is None
    assert _verified_public_visitor_id('not-a-token') is None


def test_shared_platform_ai_credentials_override_legacy_primary_settings(monkeypatch):
    from app.api import ai_routes
    from app.services import platform_provider_runtime
    from app.core.config import settings
    monkeypatch.setattr(platform_provider_runtime, "get_platform_shared_credentials", lambda key: {
        "provider": "openai-compatible", "base_url": "https://ai.example.test/v1",
        "api_key": "platform-managed-key", "model": "shared-model",
    })
    monkeypatch.setattr(settings, "integration_ai_enabled", True)
    monkeypatch.setattr(settings, "ai_base_url", "https://legacy.example.test/v1")
    monkeypatch.setattr(settings, "ai_api_key", "legacy-key")
    monkeypatch.setattr(settings, "ai_model", "legacy-model")
    providers = ai_routes._configured_providers()
    assert providers[0] == {
        "name": "openai-compatible", "base_url": "https://ai.example.test/v1",
        "api_key": "platform-managed-key", "model": "shared-model",
    }
    assert all(item["api_key"] != "legacy-key" for item in providers)
