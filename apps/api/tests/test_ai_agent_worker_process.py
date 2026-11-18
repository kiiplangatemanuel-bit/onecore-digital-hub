from pathlib import Path

import pytest

from app.workers.onecore_ai_agent_worker import _worker_configuration


def test_http_worker_uses_authenticated_api_without_database_credentials():
    source = (Path(__file__).parents[1] / "app" / "workers" / "onecore_ai_agent_worker.py").read_text(encoding="utf-8")
    assert 'ONECORE_AI_WORKER_TOKEN' in source
    assert 'ONECORE_AI_WORKER_API_URL' in source
    assert '/api/v1/ai-platform/internal/agent-worker/tick' in source
    assert 'x-onecore-ai-worker-token' in source
    assert 'httpx.Client' in source
    assert 'parsed.scheme != "https"' in source
    assert 'follow_redirects=False' in source
    assert 'trust_env=False' in source
    assert 'ONECORE_AI_WORKER_API_HOSTPORT' not in source
    assert 'signal.SIGTERM' in source
    assert 'signal.SIGINT' in source
    assert 'SessionLocal' not in source
    assert 'DATABASE_URL' not in source
    assert 'ALEMBIC_DATABASE_URL' not in source


def test_api_can_disable_embedded_worker_when_external_worker_is_deployed():
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'ONECORE_AI_WORKER_MODE' in source
    assert '== "external"' in source
    assert 'dedicated worker service owns the queue' in source


def test_dedicated_worker_deployment_instructions_cover_api_boundary_and_approval():
    docs = (Path(__file__).parents[1] / "docs" / "AI_AGENT_WORKER.md").read_text(encoding="utf-8")
    for expected in ("python -m app.workers.onecore_ai_agent_worker",
                     "ONECORE_AI_WORKER_API_URL", "ONECORE_AI_WORKER_TOKEN",
                     "no database connection", "queued → running → completed",
                     "revoked membership"):
        assert expected in docs


def test_platform_ai_deployment_contract_uses_the_registered_https_tick_route():
    docs = (Path(__file__).parents[3] / "docs" / "ONECORE_AI_DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "/api/v1/ai-platform/internal/agent-worker/tick" in docs
    assert "HTTPS" in docs
    assert "/api/v1/ai-platform/internal/worker/run-once" not in docs


def test_render_blueprint_uses_the_http_worker_without_database_or_signing_secrets():
    production_blueprint = (Path(__file__).parents[3] / "render.yaml").read_text(encoding="utf-8")
    production_worker = production_blueprint.split("name: onecore-ai-agent-worker", 1)[1]
    assert "python -m app.workers.onecore_ai_agent_worker" in production_worker
    assert "ONECORE_AI_WORKER_API_URL" in production_worker
    assert "DATABASE_URL" not in production_worker
    assert "ALEMBIC_DATABASE_URL" not in production_worker
    assert "SECRET_KEY" not in production_worker

    staging_blueprint = (Path(__file__).parents[3] / "render.ai-staging.yaml").read_text(encoding="utf-8")
    staging_worker = staging_blueprint.split("name: onecore-ai-staging-worker", 1)[1]
    assert "python -m app.workers.onecore_ai_agent_worker" in staging_worker
    assert "ONECORE_AI_WORKER_API_URL" in staging_worker
    assert "ONECORE_AI_WORKER_API_HOSTPORT" not in staging_worker
    assert "DATABASE_URL" not in staging_worker
    assert "ALEMBIC_DATABASE_URL" not in staging_worker
    assert "SECRET_KEY" not in staging_worker



def test_ai_worker_rejects_non_https_api_endpoint(monkeypatch):
    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "test-worker-token")
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", "http://onecore-api.internal")
    with pytest.raises(RuntimeError, match="HTTPS"):
        _worker_configuration()



@pytest.mark.parametrize("url", [
    "https://user:password@onecore-api.example",
    "https://onecore-api.example:8443",
    "https://onecore-api.example?redirect=https://evil.example",
    "https://onecore-api.example#fragment",
    "https://onecore-api.example/api-prefix",
])
def test_ai_worker_rejects_non_origin_api_urls(monkeypatch, url):
    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "test-worker-token")
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", url)
    with pytest.raises(RuntimeError, match="HTTPS"):
        _worker_configuration()


def test_ai_worker_requires_https_endpoint_and_shared_token(monkeypatch):
    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "test-worker-token")
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", "https://onecore-api.example")
    endpoint, headers = _worker_configuration()
    assert endpoint == "https://onecore-api.example/api/v1/ai-platform/internal/agent-worker/tick"
    assert headers == {"x-onecore-ai-worker-token": "test-worker-token"}
