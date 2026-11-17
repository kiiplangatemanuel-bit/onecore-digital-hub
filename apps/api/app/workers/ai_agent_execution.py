"""Background OneCore AI approved-action worker.

Runs one durable, database-locked job per tick. It reuses the same executor as
the internal authenticated endpoint, so tenant and permission checks remain
identical for in-process and separately hosted worker execution.
"""
import os
from starlette.requests import Request
from app.core.database import SessionLocal
from app.api.ai_platform_routes import run_ai_agent_worker_once


def run_one_ai_agent_job():
    token = os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip()
    if not token:
        return {"processed": False, "disabled": True}
    request = Request({
        "type": "http",
        "method": "POST",
        "path": "/api/v1/ai-platform/internal/agent-worker/tick",
        "query_string": b"",
        "headers": [(b"x-onecore-ai-worker-token", token.encode("utf-8"))],
        "scheme": "http",
        "server": ("127.0.0.1", 8000),
        "client": ("127.0.0.1", 0),
    })
    db = SessionLocal()
    try:
        return run_ai_agent_worker_once(request, db)
    finally:
        db.close()
