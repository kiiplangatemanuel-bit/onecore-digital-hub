import pytest

from app.services.ai_agent_retry import MAX_AGENT_JOB_ATTEMPTS, agent_job_retry_plan


class _HttpFailure(Exception):
    def __init__(self, status_code):
        self.status_code = status_code


@pytest.mark.parametrize(("status", "attempt", "delay"), [
    (408, 1, 30), (425, 1, 30), (429, 2, 60),
    (503, 1, 30), (503, 2, 60), (503, 3, 0),
])
def test_agent_job_retry_plan_classifies_http_failures(status, attempt, delay):
    retry, retry_delay = agent_job_retry_plan(_HttpFailure(status), attempt)
    assert retry is (delay > 0)
    assert retry_delay == delay


@pytest.mark.parametrize("exc", [
    TimeoutError(), ConnectionError(),
    type("ConnectError", (Exception,), {})(),
])
def test_agent_job_retry_plan_retries_transient_transport_errors(exc):
    assert agent_job_retry_plan(exc, 1) == (True, 30)


def test_agent_job_retry_plan_does_not_retry_authorization_or_validation_failures():
    assert agent_job_retry_plan(_HttpFailure(403), 1) == (False, 0)
    assert agent_job_retry_plan(ValueError("invalid action"), 1) == (False, 0)


def test_agent_job_retry_plan_enforces_attempt_limit():
    assert MAX_AGENT_JOB_ATTEMPTS == 3
    assert agent_job_retry_plan(TimeoutError(), 3) == (False, 0)
    assert agent_job_retry_plan(TimeoutError(), 10) == (False, 0)
