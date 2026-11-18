"""HTTP-only client for the API-owned approved OneCore AI job queue.

This process never opens a database session. The API owns queue claims,
tenant authorization, action execution and audit records.
"""
import os

import httpx

from app.workers.onecore_ai_agent_worker import _worker_configuration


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
