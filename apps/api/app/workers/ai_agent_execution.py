"""API-internal caller for the approved OneCore AI job tick.

The FastAPI lifespan invokes this helper; it is not a standalone process.
The API owns queue claims, tenant authorization, action execution and audit records.
"""
import os

import httpx

from urllib.parse import urlsplit


def _worker_configuration():
    token = os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip()
    api_url = os.getenv("ONECORE_AI_WORKER_API_URL", "").strip().rstrip("/")
    try:
        parsed = urlsplit(api_url)
        port = parsed.port
    except ValueError as exc:
        raise RuntimeError("ONECORE_AI_WORKER_API_URL is invalid") from exc
    if (not token or parsed.scheme != "https" or not parsed.hostname
            or parsed.username or parsed.password or port not in (None, 443)
            or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
        raise RuntimeError("AI API origin and internal token are required")
    return api_url + "/api/v1/ai-platform/internal/agent-worker/tick", {
        "x-onecore-ai-worker-token": token
    }


def run_one_ai_agent_job():
    if not os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip():
        return {"processed": False, "disabled": True}

    endpoint, headers = _worker_configuration()
    with httpx.Client(
        timeout=httpx.Timeout(50.0, connect=8.0),
        follow_redirects=False,
        trust_env=False,
    ) as client:
        response = client.post(endpoint, headers=headers)
        if response.status_code == 404:
            raise RuntimeError("OneCore AI worker endpoint rejected its configuration")
        response.raise_for_status()
        result = response.json()

    if not isinstance(result, dict):
        raise RuntimeError("OneCore AI worker endpoint returned an invalid response")
    return result
