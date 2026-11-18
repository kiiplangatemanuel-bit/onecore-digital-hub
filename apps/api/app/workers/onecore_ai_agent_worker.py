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


def run():
    token = os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip()
    api_url = os.getenv("ONECORE_AI_WORKER_API_URL", "").strip().rstrip("/")
    api_hostport = os.getenv("ONECORE_AI_WORKER_API_HOSTPORT", "").strip()
    if not api_url and api_hostport:
        api_url = "http://" + api_hostport
    local_http = api_url.startswith(("http://127.0.0.1", "http://localhost"))
    if not token or not (api_url.startswith("https://") or local_http):
        raise RuntimeError("ONECORE_AI_WORKER_TOKEN and an HTTPS API URL are required")
    endpoint = api_url + "/api/v1/ai-platform/internal/agent-worker/tick"
    headers = {"x-onecore-ai-worker-token": token}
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
