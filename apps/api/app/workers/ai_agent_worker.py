"""Dedicated OneCore AI agent worker process.

Run with: python -m app.workers.ai_agent_worker
This process drains only approved durable jobs. The executor revalidates the
approving actor, tenant membership, entitlement and permissions before actions.
"""
import logging
import os
import signal
import time

from app.workers.ai_agent_execution import run_one_ai_agent_job

logger = logging.getLogger("onecore.ai_agent_worker")


def main() -> None:
    if not os.getenv("ONECORE_AI_WORKER_TOKEN", "").strip():
        raise SystemExit("ONECORE_AI_WORKER_TOKEN is required; refusing to start")
    idle_seconds = max(1, min(int(os.getenv("ONECORE_AI_WORKER_IDLE_SECONDS", "2")), 30))
    error_seconds = max(1, min(int(os.getenv("ONECORE_AI_WORKER_ERROR_SECONDS", "5")), 60))
    stopping = False

    def stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logger.info("OneCore AI execution worker started")

    while not stopping:
        try:
            result = run_one_ai_agent_job()
            if result.get("processed"):
                logger.info("Completed AI job %s (%s actions)", result.get("job_id"), result.get("actions"))
            else:
                time.sleep(idle_seconds)
        except Exception:
            logger.exception("AI worker iteration failed")
            time.sleep(error_seconds)

    logger.info("OneCore AI execution worker stopped")


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    main()
