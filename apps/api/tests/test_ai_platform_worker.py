from app.main import app


def test_approved_agent_worker_tick_route_is_registered():
    path = "/api/v1/ai-platform/internal/agent-worker/tick"
    assert path in app.openapi()["paths"]
    assert "post" in app.openapi()["paths"][path]


def test_ai_agent_worker_stays_disabled_without_server_secret(monkeypatch):
    from app.workers.ai_agent_execution import run_one_ai_agent_job
    monkeypatch.delenv("ONECORE_AI_WORKER_TOKEN", raising=False)
    assert run_one_ai_agent_job() == {"processed": False, "disabled": True}

def test_ai_agent_execution_client_calls_authenticated_api_without_database(monkeypatch):
    import httpx
    from pathlib import Path
    from app.workers import ai_agent_execution

    source = (Path(__file__).parents[1] / "app" / "workers" / "ai_agent_execution.py").read_text(encoding="utf-8")
    assert "SessionLocal" not in source
    assert "run_ai_agent_worker_once" not in source

    calls = {}
    class Response:
        status_code = 200
        def raise_for_status(self):
            return None
        def json(self):
            return {"processed": True, "job_id": 42, "status": "completed"}
    class Client:
        def __init__(self, **kwargs):
            calls["client_options"] = kwargs
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def post(self, url, headers):
            calls["url"], calls["headers"] = url, headers
            return Response()

    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "worker-test-token")
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", "https://api.onecore.test/")
    monkeypatch.setattr(httpx, "Client", Client)
    assert ai_agent_execution.run_one_ai_agent_job() == {
        "processed": True, "job_id": 42, "status": "completed",
    }
    assert calls["url"] == "https://api.onecore.test/api/v1/ai-platform/internal/agent-worker/tick"
    assert calls["headers"] == {"x-onecore-ai-worker-token": "worker-test-token"}
    assert calls["client_options"]["trust_env"] is False
    assert calls["client_options"]["follow_redirects"] is False


def test_embedded_ai_worker_is_default_until_external_worker_is_deployed_and_expired_leases_are_recovered():
    from pathlib import Path
    main_source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'os.getenv("ONECORE_AI_WORKER_MODE", "embedded")' in main_source
    source = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = source.index("def run_ai_agent_worker_once")
    section = source[start:start + 7000]
    assert "stale_before = now - timedelta(minutes=3)" in section
    assert 'OneCoreAIAgentJob.status == "running"' in section
    assert "OneCoreAIAgentJob.locked_at <= stale_before" in section
    assert "int(job.attempts or 0) >= 3" in section
    assert '"execution_status": "failed"' in section
    assert '"onecore_ai.agent_run.failed"' in section
    assert "Execution lease expired after three attempts" in section


def test_render_ai_workers_have_no_database_or_application_signing_secrets():
    from pathlib import Path
    root = Path(__file__).parents[3]
    for filename, service_name in (
        ("render.yaml", "onecore-ai-agent-worker"),
        ("render.ai-staging.yaml", "onecore-ai-staging-worker"),
    ):
        source = (root / filename).read_text(encoding="utf-8")
        worker = source.split(f"name: {service_name}", 1)[1].split("\n  - type:", 1)[0]
        for forbidden in ("DATABASE_URL", "SUPABASE_DB_URL", "ALEMBIC_DATABASE_URL",
                          "ONECORE_DATABASE_RUNTIME_ROLE", "SECRET_KEY", "OPENAI_API_KEY"):
            assert forbidden not in worker
        assert "ONECORE_AI_WORKER_API_URL" in worker
        assert "ONECORE_AI_WORKER_TOKEN" in worker


def test_superadmin_ai_overview_uses_the_restricted_worker_scope_after_root_guard():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = source.index("def superadmin_ai_overview")
    section = source[start:start + 1200]
    assert "Depends(require_root_superadmin)" in section
    assert "set_config('app.ai_worker', 'true', true)" in section


def test_ai_agent_worker_tick_is_fail_closed_by_default():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = source.index('def run_ai_agent_worker_once')
    section = source[start:start + 900]
    assert 'ONECORE_AI_AGENT_EXECUTION_ENABLED' in section
    assert 'return {"processed": False, "disabled": True}' in section


def test_openai_api_key_is_accepted_as_provider_secret(monkeypatch):
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-placeholder-secret")
    from app.core.config import Settings
    assert Settings(_env_file=None).ai_api_key == "test-only-placeholder-secret"
