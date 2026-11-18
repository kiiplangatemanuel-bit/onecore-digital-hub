from app.main import app


def test_approved_agent_worker_tick_route_is_registered():
    path = "/api/v1/ai-platform/internal/agent-worker/tick"
    assert path in app.openapi()["paths"]
    assert "post" in app.openapi()["paths"][path]


def test_dedicated_ai_worker_rejects_non_https_and_host_prefix_bypass():
    from app.workers.onecore_ai_agent_worker import _valid_api_origin

    assert _valid_api_origin("https://onecore-digital-hub.onrender.com") is True
    assert _valid_api_origin("http://127.0.0.1:8000") is True
    assert _valid_api_origin("http://localhost:8000") is True
    assert _valid_api_origin("http://localhost.attacker.example") is False
    assert _valid_api_origin("http://api.example.test") is False
    assert _valid_api_origin("https://user:password@api.example.test") is False
    assert _valid_api_origin("https://api.example.test/path") is False
    assert _valid_api_origin("https://api.example.test?token=bad") is False


def test_ai_agent_worker_stays_disabled_without_server_secret(monkeypatch):
    from app.workers.ai_agent_execution import run_one_ai_agent_job
    monkeypatch.delenv("ONECORE_AI_WORKER_TOKEN", raising=False)
    assert run_one_ai_agent_job() == {"processed": False, "disabled": True}

def test_ai_worker_execution_uses_authenticated_api_without_database_access(monkeypatch):
    import httpx
    from app.workers import ai_agent_execution
    from pathlib import Path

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
        def __init__(self, timeout):
            calls["timeout"] = timeout
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def post(self, url, headers):
            calls["url"] = url
            calls["headers"] = headers
            return Response()

    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "worker-test-token")
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", "https://api.onecore.test/")
    monkeypatch.setattr(httpx, "Client", Client)

    assert ai_agent_execution.run_one_ai_agent_job() == {
        "processed": True, "job_id": 42, "status": "completed",
    }
    assert calls["url"] == "https://api.onecore.test/api/v1/ai-platform/internal/agent-worker/tick"
    assert calls["headers"] == {"x-onecore-ai-worker-token": "worker-test-token"}


def test_ai_worker_rejects_non_https_api_origins(monkeypatch):
    import pytest
    from app.workers.ai_agent_execution import run_one_ai_agent_job

    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "worker-test-token")
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", "http://api.onecore.test")
    with pytest.raises(RuntimeError, match="HTTPS API origin"):
        run_one_ai_agent_job()

    from app.workers.ai_agent_execution import run_one_ai_agent_job
    monkeypatch.setenv("ONECORE_AI_WORKER_API_URL", "http://localhost:8000")
    monkeypatch.setattr("httpx.Client.post", lambda *_args, **_kwargs: type("Response", (), {"status_code": 200, "raise_for_status": lambda self: None, "json": lambda self: {"processed": False}})())
    assert run_one_ai_agent_job() == {"processed": False}


def test_ai_worker_endpoint_rejects_missing_or_incorrect_shared_token(monkeypatch):
    from types import SimpleNamespace
    from app.api.ai_platform_routes import _worker_token_valid

    monkeypatch.setenv("ONECORE_AI_WORKER_TOKEN", "expected-worker-token")
    assert _worker_token_valid(SimpleNamespace(headers={"x-onecore-ai-worker-token": "expected-worker-token"})) is True
    assert _worker_token_valid(SimpleNamespace(headers={"x-onecore-ai-worker-token": "wrong-token"})) is False
    assert _worker_token_valid(SimpleNamespace(headers={})) is False


def test_ai_worker_endpoint_fails_closed_when_execution_flag_is_off(monkeypatch):
    from app.api.ai_platform_routes import _agent_execution_enabled

    for value in (None, "", "false", "0", "no", "off"):
        if value is None:
            monkeypatch.delenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", raising=False)
        else:
            monkeypatch.setenv("ONECORE_AI_AGENT_EXECUTION_ENABLED", value)
        assert _agent_execution_enabled() is False


def test_superadmin_ai_overview_uses_the_restricted_worker_scope_after_root_guard():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = source.index("def superadmin_ai_overview")
    section = source[start:start + 1200]
    assert "Depends(require_root_superadmin)" in section
    assert "set_config('app.ai_worker', 'true', true)" in section


def test_render_ai_workers_receive_no_database_credentials():
    from pathlib import Path

    root = Path(__file__).parents[3]
    for filename, service_name in (
        ("render.yaml", "onecore-ai-agent-worker"),
        ("render.ai-staging.yaml", "onecore-ai-staging-worker"),
    ):
        source = (root / filename).read_text(encoding="utf-8")
        worker = source.split(f"name: {service_name}", 1)[1].split("\n  - type:", 1)[0]
        assert "ONECORE_AI_WORKER_API_URL" in worker
        for forbidden in ("DATABASE_URL", "SUPABASE_DB_URL", "ALEMBIC_DATABASE_URL", "ONECORE_DATABASE_RUNTIME_ROLE", "SECRET_KEY"):
            assert forbidden not in worker


def test_embedded_ai_worker_is_opt_in_and_external_mode_is_default():
    from pathlib import Path
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'os.getenv("ONECORE_AI_WORKER_MODE", "external")' in source


def test_ai_agent_worker_recovers_expired_leases_and_caps_crash_retries():
    from pathlib import Path

    source = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = source.index('def run_ai_agent_worker_once')
    section = source[start: start + 6500]
    assert 'stale_before = now - timedelta(minutes=3)' in section
    assert 'OneCoreAIAgentJob.status == "running"' in section
    assert 'OneCoreAIAgentJob.locked_at <= stale_before' in section
    assert 'int(job.attempts or 0) >= 3' in section
    assert 'Execution lease expired after three attempts' in section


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
