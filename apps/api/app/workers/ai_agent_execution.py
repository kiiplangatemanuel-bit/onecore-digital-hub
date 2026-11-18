"""HTTP-only client for approved OneCore AI agent execution.

The API owns the queue, database transactions, tenant authorization, permission
checks, action allow-list and audit records. This process never opens a database
connection; it submits one authenticated tick to the existing API service.
"""
import os

import httpx


def run_one_ai_agent_job():
    token = os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip()
    if not token:
        return {"processed": False, "disabled": True}

    api_url = os.getenv("ONECORE_AI_WORKER_API_URL", "").strip().rstrip("/")
    if not api_url.startswith("https://"):
        raise RuntimeError("ONECORE_AI_WORKER_API_URL must be an HTTPS API origin")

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
