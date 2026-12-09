"""The engine's client sends one request and never retries (SPEC-03 AC-ENG-26; RN-ENG-07, Q-309)."""

from __future__ import annotations

from datetime import timedelta

import httpx
import pytest

from apps.integrations import engine
from apps.integrations.engine import ErrorReason
from tests.fakes.engine import http_transport
from tests.integrations.engine.http.helpers import Recorder, call


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_AC_ENG_26_503_sends_one_request(method: str) -> None:
    provider = Recorder(lambda request: httpx.Response(503, text="busy"))
    with http_transport(provider.transport), pytest.raises(engine.IntegrationError) as caught:
        call(method, mutating=False)
    assert len(provider.requests) == 1
    assert type(caught.value) is engine.ProviderUnavailable
    assert caught.value.retryable


@pytest.mark.parametrize(("header", "wait"), [("30", timedelta(seconds=30)), (None, None)])
def test_AC_ENG_26_429_sends_one_request_with_retry_after(
    header: str | None, wait: timedelta | None
) -> None:
    headers = {} if header is None else {"Retry-After": header}
    provider = Recorder(lambda request: httpx.Response(429, headers=headers))
    with http_transport(provider.transport), pytest.raises(engine.ProviderRateLimited) as caught:
        call("POST")
    assert len(provider.requests) == 1
    assert (caught.value.retry_after, caught.value.reason) == (
        wait,
        ErrorReason.PROVIDER_RATE_LIMITED,
    )


def test_RN_ENG_07_a_timeout_is_not_retried() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    provider = Recorder(slow)
    with http_transport(provider.transport), pytest.raises(engine.ProviderUnavailable) as caught:
        call()
    assert len(provider.requests) == 1
    assert caught.value.reason is ErrorReason.TIMEOUT
    # Raised outside the ``except``: nothing keeps httpx's exception and its URL (RN-ENG-18).
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
