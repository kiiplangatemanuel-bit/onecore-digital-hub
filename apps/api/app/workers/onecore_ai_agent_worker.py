"""HTTP-polling worker for durable approved OneCore AI agent jobs.

The worker has no database credentials. The API owns tenant authorization,
transaction boundaries, action allow-lists and audit records.
"""
import logging
import os
import signal
import time
from urllib.parse import urlsplit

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
    try:
        parsed = urlsplit(api_url)
        port = parsed.port
    except ValueError as exc:
        raise RuntimeError("ONECORE_AI_WORKER_API_URL is invalid") from exc
    if (
        not token or parsed.scheme != "https" or not parsed.hostname
        or parsed.username or parsed.password or port not in (None, 443)
        or parsed.query or parsed.fragment or parsed.path not in ("", "/")
    ):
        raise RuntimeError(
            "ONECORE_AI_WORKER_TOKEN and an HTTPS ONECORE_AI_WORKER_API_URL origin are required"
        )
    endpoint = api_url + "/api/v1/ai-platform/internal/agent-worker/tick"
    headers = {"x-onecore-ai-worker-token": token}
    return endpoint, headers


def _retry_delay(response, failure_count: int) -> int:
    retry_after = response.headers.get("retry-after") if response is not None else None
    if retry_after:
        try:
            return max(1, min(60, int(float(retry_after))))
        except (TypeError, ValueError, OverflowError):
            pass
    return min(60, 2 ** min(max(failure_count - 1, 0), 6))


def run():
    endpoint, headers = _worker_configuration()
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    failure_count = 0
    with httpx.Client(timeout=httpx.Timeout(50.0, connect=8.0), follow_redirects=False, trust_env=False) as client:
        while not stopping:
            response = None
            try:
                response = client.post(endpoint, headers=headers)
                status = response.status_code
                if 300 <= status < 400 or (400 <= status < 500 and status != 429):
                    raise RuntimeError(f"AI worker API rejected request (HTTP {status})")
                response.raise_for_status()
                result = response.json()
                failure_count = 0
                if result.get("processed"):
                    log.info("AI agent job processed: job_id=%s status=%s",
                             result.get("job_id"), result.get("status"))
                else:
                    time.sleep(4)
            except RuntimeError:
                # Authentication, authorization and contract errors are
                # configuration failures; retrying them would hide the fault.
                raise
            except Exception as exc:
                failure_count += 1
                delay = _retry_delay(response, failure_count)
                log.warning("AI agent worker request failed: %s; retry_in=%ss",
                            type(exc).__name__, delay)
                if not stopping:
                    time.sleep(delay)


if __name__ == "__main__":
    run()
