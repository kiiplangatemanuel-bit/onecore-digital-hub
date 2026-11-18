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
    try:
        parsed = urlsplit(api_url)
        local_http = parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
        valid_origin = (
            bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.path in ("", "/")
            and not parsed.query
            and not parsed.fragment
            and (parsed.scheme == "https" or local_http)
        )
    except ValueError:
        valid_origin = False
    if not valid_origin:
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
