from pathlib import Path


def test_ai_worker_execution_is_embedded_in_the_existing_api_service():
    root = Path(__file__).parents[3]
    main = (root / "apps" / "api" / "app" / "main.py").read_text(encoding="utf-8")
    blueprint = (root / "render.yaml").read_text(encoding="utf-8")
    assert 'asyncio.create_task(_ai_agent_execution_loop())' in main
    assert 'name: onecore-digital-hub' in blueprint
    assert 'name: onecore-ai-agent-worker' not in blueprint
    assert 'ONECORE_AI_WORKER_MODE' not in blueprint
    assert not (root / "apps" / "api" / "app" / "workers" / "ai_agent_worker.py").exists()
    assert not (root / "apps" / "api" / "app" / "workers" / "onecore_ai_agent_worker.py").exists()


def test_ai_internal_tick_requires_server_token_and_execution_flag():
    routes = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = routes.index('def run_ai_agent_worker_once')
    section = routes[start:start + 1000]
    assert '_worker_token_valid(request)' in section
    assert 'ONECORE_AI_AGENT_EXECUTION_ENABLED' in section
    assert 'return {"processed": False, "disabled": True}' in section


def test_ai_jobs_are_claimed_once_with_database_row_lock_and_retry_lease():
    routes = (Path(__file__).parents[1] / "app" / "api" / "ai_platform_routes.py").read_text(encoding="utf-8")
    start = routes.index('def run_ai_agent_worker_once')
    section = routes[start:start + 6000]
    assert '.with_for_update(skip_locked=True)' in section
    assert 'stale_before = now - timedelta(minutes=3)' in section
    assert 'job.locked_at = now' in section
    assert 'job.attempts = int(job.attempts or 0) + 1' in section


def test_email_delivery_runs_in_the_same_api_lifespan_and_uses_idempotency():
    root = Path(__file__).parents[3]
    main = (root / "apps" / "api" / "app" / "main.py").read_text(encoding="utf-8")
    email_path = root / "apps" / "api" / "app" / "workers" / "identity_email_delivery.py"
    email = email_path.read_text(encoding="utf-8")
    compose = (root / "apps" / "api" / "docker-compose.yml").read_text(encoding="utf-8")
    assert 'asyncio.create_task(_identity_email_delivery_loop())' in main
    assert '"Idempotency-Key"' in email
    assert 'f"onecore-identity-email-{delivery_id}"' in email
    assert '.with_for_update(skip_locked=True)' in email
    assert 'def main(' not in email
    assert 'if __name__ == "__main__"' not in email
    assert 'identity-email-worker:' not in compose
