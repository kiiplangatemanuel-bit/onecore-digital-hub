from app.main import app


def test_approved_agent_worker_tick_route_is_registered():
    path = "/api/v1/ai-platform/internal/agent-worker/tick"
    assert path in app.openapi()["paths"]
    assert "post" in app.openapi()["paths"][path]


def test_ai_agent_worker_stays_disabled_without_server_secret(monkeypatch):
    from app.workers.ai_agent_execution import run_one_ai_agent_job
    monkeypatch.delenv("ONECORE_AI_WORKER_TOKEN", raising=False)
    assert run_one_ai_agent_job() == {"processed": False, "disabled": True}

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
