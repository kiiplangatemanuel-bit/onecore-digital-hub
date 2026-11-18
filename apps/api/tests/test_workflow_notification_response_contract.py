import pytest
import httpx

from app.workers.workflow_notification_delivery import (
    ProviderDeliveryError,
    _check_provider_response,
)


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308, 400, 401, 403, 404])
def test_non_success_provider_responses_are_not_marked_accepted(status):
    response = httpx.Response(status, request=httpx.Request("POST", "https://provider.example/messages"))
    with pytest.raises(ProviderDeliveryError) as error:
        _check_provider_response(response)
    assert error.value.retryable is False


@pytest.mark.parametrize("status", [408, 425, 429, 500, 502, 503, 504])
def test_transient_provider_responses_remain_retryable(status):
    response = httpx.Response(status, request=httpx.Request("POST", "https://provider.example/messages"))
    with pytest.raises(ProviderDeliveryError) as error:
        _check_provider_response(response)
    assert error.value.retryable is True


@pytest.mark.parametrize("status", [200, 201, 202, 204])
def test_only_successful_provider_responses_are_accepted(status):
    response = httpx.Response(
        status, json={"status": "accepted"},
        request=httpx.Request("POST", "https://provider.example/messages"),
    )
    assert _check_provider_response(response) == {"status": "accepted"}
