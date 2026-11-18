"""Retry classification for approved OneCore AI agent jobs."""
from __future__ import annotations


MAX_AGENT_JOB_ATTEMPTS = 3


def agent_job_retry_plan(exc: Exception, attempts: int) -> tuple[bool, int]:
    """Return (should_retry, delay_seconds) for safe transient failures only."""
    status_code = getattr(exc, "status_code", None)
    retryable_status = (
        isinstance(status_code, int)
        and (status_code in {408, 425, 429} or status_code >= 500)
    )
    error_name = type(exc).__name__
    retryable_transport = (
        isinstance(exc, (TimeoutError, ConnectionError))
        or error_name in {
            "ConnectError", "ConnectTimeout", "ReadError", "ReadTimeout",
            "WriteError", "WriteTimeout", "PoolTimeout", "RemoteProtocolError",
        }
    )
    if attempts >= MAX_AGENT_JOB_ATTEMPTS or not (retryable_status or retryable_transport):
        return False, 0
    return True, min(300, 30 * (2 ** max(attempts - 1, 0)))
