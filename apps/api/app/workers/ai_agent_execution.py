"""HTTP-only client for approved OneCore AI agent execution.

The API owns the queue, database transactions, tenant authorization, permission
checks, action allow-list and audit records. This process never opens a database
connection; it submits one authenticated tick to the existing API service.
"""
import os
from urllib.parse import urlsplit

import httpx


def run_one_ai_agent_job():
    token = os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip()
    if not token:
        return {"processed": False, "disabled": True}

    api_url = os.getenv("ONECORE_AI_WORKER_API_URL", "").strip().rstrip("/")
    parsed = urlsplit(api_url)
    local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if (not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment
            or (parsed.scheme != "https" and not local_http)):
        raise RuntimeError("ONECORE_AI_WORKER_API_URL must be a valid HTTPS API origin")

    endpoint = api_url + "/api/v1/ai-platform/internal/agent-worker/tick"
    headers = {"x-onecore-ai-worker-token": token}
    with httpx.Client(timeout=httpx.Timeout(50.0, connect=8.0)) as client:
        response = client.post(endpoint, headers=headers)
        if response.status_code == 404:
            raise RuntimeError("OneCore AI worker endpoint rejected its configuration")
        response.raise_for_status()
        result = response.json()

    if not isinstance(result, dict):
        raise RuntimeError("OneCore AI worker endpoint returned an invalid response")
    return result
