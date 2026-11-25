from pathlib import Path

from app.main import app


def test_approved_agent_worker_tick_route_is_registered():
    path = "/api/v1/ai-platform/internal/agent-worker/tick"
    assert path in app.openapi()["paths"]
    assert "post" in app.openapi()["paths"][path]


def test_ai_agent_worker_stays_disabled_without_server_secret(monkeypatch):
    from app.workers.ai_agent_execution import run_one_ai_agent_job
    monkeypatch.delenv("ONECORE_AI_WORKER_TOKEN", raising=False)
    assert run_one_ai_agent_job() == {"processed": False, "disabled": True}


def test_ai_execution_is_owned_by_api_lifespan_without_external_worker_mode():
    root = Path(__file__).parents[3]
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    blueprint = (root / "render.yaml").read_text(encoding="utf-8")
    assert "ONECORE_AI_WORKER_MODE" not in source
    assert "ONECORE_AI_WORKER_MODE" not in blueprint
    assert "run_one_ai_agent_job" in source
    assert 'asyncio.create_task(_ai_agent_execution_loop())' in source
    assert not (Path(__file__).parents[1] / "app" / "workers" / "ai_agent_worker.py").exists()
    assert not (Path(__file__).parents[1] / "app" / "workers" / "onecore_ai_agent_worker.py").exists()


def test_ai_worker_claim_is_concurrency_safe_and_recovers_expired_leases():
    source = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = source.index("def run_ai_agent_worker_once")
    section = source[start:start + 12000]
    assert ".with_for_update(skip_locked=True)" in section
    assert "stale_before = now - timedelta(minutes=3)" in section
    assert 'OneCoreAIAgentJob.status == "running"' in section
    assert "OneCoreAIAgentJob.locked_at <= stale_before" in section
    assert "int(job.attempts or 0) >= 3" in section
    assert '"execution_status": "failed"' in section
    assert '"onecore_ai.agent_run.failed"' in section


def test_render_api_service_hosts_ai_and_email_configuration_without_worker_services():
    root = Path(__file__).parents[3]
    blueprint = (root / "render.yaml").read_text(encoding="utf-8")
    assert "name: onecore-digital-hub" in blueprint
    assert "ONECORE_AI_WORKER_MODE" in blueprint
    assert "value: embedded" in blueprint
    assert "ONECORE_AI_WORKER_API_URL" in blueprint
    assert "https://onecore-digital-hub.onrender.com" in blueprint
    assert "ONECORE_AI_AGENT_EXECUTION_ENABLED" in blueprint
    assert "IDENTITY_EMAIL_WORKER_DATABASE_URL" in blueprint
    assert "onecore-ai-agent-worker" not in blueprint
    assert "onecore-identity-email-worker" not in blueprint


def test_email_and_ai_loops_are_started_by_the_existing_api_lifespan():
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert "asyncio.create_task(_ai_agent_execution_loop())" in source
    assert "asyncio.create_task(_identity_email_delivery_loop())" in source
    assert "run_identity_email_worker" in source
    assert "run_one_ai_agent_job" in source


def test_email_outbox_claim_uses_skip_locked_and_provider_idempotency():
    root = Path(__file__).parents[1]
    source = (root / "app" / "workers" / "identity_email_delivery.py").read_text(encoding="utf-8")
    assert ".with_for_update(skip_locked=True)" in source
    assert '"Idempotency-Key"' in source
    assert 'f"onecore-identity-email-{delivery_id}"' in source
    assert "STALE_SENDING_AFTER" in source
