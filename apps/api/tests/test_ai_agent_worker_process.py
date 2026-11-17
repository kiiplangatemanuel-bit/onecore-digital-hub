from pathlib import Path


def test_http_worker_uses_authenticated_api_without_database_credentials():
    source = (Path(__file__).parents[1] / "app" / "workers" / "onecore_ai_agent_worker.py").read_text(encoding="utf-8")
    assert 'ONECORE_AI_WORKER_TOKEN' in source
    assert 'ONECORE_AI_WORKER_API_URL' in source
    assert '/api/v1/ai-platform/internal/agent-worker/tick' in source
    assert 'x-onecore-ai-worker-token' in source
    assert 'httpx.Client' in source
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


def test_render_blueprint_uses_the_http_worker_and_does_not_pass_database_credentials():
    blueprint = (Path(__file__).parents[3] / "render.yaml").read_text(encoding="utf-8")
    worker = blueprint.split("name: onecore-ai-agent-worker", 1)[1]
    assert "python -m app.workers.onecore_ai_agent_worker" in worker
    assert "ONECORE_AI_WORKER_API_URL" in worker
    assert "DATABASE_URL" not in worker
    assert "ALEMBIC_DATABASE_URL" not in worker
    assert "SECRET_KEY" not in worker
