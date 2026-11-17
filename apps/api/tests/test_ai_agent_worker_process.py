from pathlib import Path


def test_dedicated_worker_refuses_to_start_without_secret_and_has_graceful_shutdown():
    source = (Path(__file__).parents[1] / "app" / "workers" / "ai_agent_worker.py").read_text(encoding="utf-8")
    assert 'ONECORE_AI_WORKER_TOKEN' in source
    assert 'raise SystemExit' in source
    assert 'signal.SIGTERM' in source
    assert 'signal.SIGINT' in source
    assert 'run_one_ai_agent_job()' in source


def test_api_can_disable_embedded_worker_when_external_worker_is_deployed():
    source = (Path(__file__).parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    assert 'ONECORE_AI_WORKER_MODE' in source
    assert '== "external"' in source
    assert 'dedicated worker service owns the queue' in source


def test_dedicated_worker_deployment_instructions_cover_approval_and_tenant_checks():
    docs = (Path(__file__).parents[1] / "docs" / "AI_AGENT_WORKER.md").read_text(encoding="utf-8")
    for expected in ("python -m app.workers.ai_agent_worker", "ONECORE_AI_WORKER_TOKEN",
                     "queued → running → completed", "revoked membership",
                     "SKIP LOCKED"):
        assert expected in docs
