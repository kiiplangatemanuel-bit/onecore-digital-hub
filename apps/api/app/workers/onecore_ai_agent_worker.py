"""HTTP-polling worker for durable approved OneCore AI agent jobs.

The worker has no database credentials. The API owns tenant authorization,
transaction boundaries, action allow-lists and audit records.
"""
import logging
import os
import signal
import time

import httpx

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("onecore.ai.agent_worker")
stopping = False


def _stop(*_):
    global stopping
    stopping = True


def _worker_configuration():
    token = os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip()
    api_url = os.getenv("ONECORE_AI_WORKER_API_URL", "").strip().rstrip("/")
    if not token or not api_url.startswith("https://"):
        raise RuntimeError("ONECORE_AI_WORKER_TOKEN and an HTTPS ONECORE_AI_WORKER_API_URL are required")
    endpoint = api_url + "/api/v1/ai-platform/internal/agent-worker/tick"
    headers = {"x-onecore-ai-worker-token": token}
    return endpoint, headers


def run():
    endpoint, headers = _worker_configuration()
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    with httpx.Client(timeout=httpx.Timeout(50.0, connect=8.0)) as client:
        while not stopping:
            try:
                response = client.post(endpoint, headers=headers)
                if response.status_code == 404:
                    raise RuntimeError("AI worker endpoint rejected its configuration")
                response.raise_for_status()
                result = response.json()
                if result.get("processed"):
                    log.info("AI agent job processed: job_id=%s status=%s",
                             result.get("job_id"), result.get("status"))
                else:
                    time.sleep(4)
            except Exception as exc:
                log.warning("AI agent worker request failed: %s", type(exc).__name__)
                time.sleep(8)


if __name__ == "__main__":
    run()
