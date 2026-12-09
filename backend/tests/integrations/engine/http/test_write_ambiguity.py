"""A write through the client: ambiguous once it may have arrived (SPEC-03 AC-ENG-32).

RN-ENG-05, RN-ENG-11 (Q-326 a)): after sending, a 5xx or a timeout of a write is
``ProviderUnknown`` and not retryable; a connection that failed before sending is
``ProviderUnavailable(connection_failed)``. A read that gets a 503 is ``ProviderUnavailable``
(AC-ENG-04). Always one request: the engine never retries (RN-ENG-07).
"""

from __future__ import annotations

import httpx
import pytest

from apps.integrations import engine
from apps.integrations.engine import ErrorReason
from tests.fakes.engine import http_transport
from tests.integrations.engine.http.helpers import Recorder, call


def _failing(error: type[httpx.TransportError]) -> Recorder:
    def answer(request: httpx.Request) -> httpx.Response:
        raise error("failed", request=request)

    return Recorder(answer)


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_AC_ENG_32_write_5xx_through_client_is_unknown_with_one_request(
    method: str, status: int
) -> None:
    provider = Recorder(lambda request: httpx.Response(status, text="maybe"))
    with http_transport(provider.transport), pytest.raises(engine.IntegrationError) as caught:
        call(method)
    assert len(provider.requests) == 1
    assert type(caught.value) is engine.ProviderUnknown
    assert not caught.value.retryable


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.WriteTimeout])
def test_AC_ENG_32_write_read_timeout_is_unknown(error: type[httpx.TransportError]) -> None:
    provider = _failing(error)
    with http_transport(provider.transport), pytest.raises(engine.IntegrationError) as caught:
        call("POST")
    assert len(provider.requests) == 1
    assert type(caught.value) is engine.ProviderUnknown
    assert (caught.value.reason, caught.value.retryable) == (ErrorReason.TIMEOUT, False)
    assert caught.value.__context__ is None


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ConnectTimeout])
def test_AC_ENG_32_connect_error_is_connection_failed(
    method: str, error: type[httpx.TransportError]
) -> None:
    provider = _failing(error)
    with http_transport(provider.transport), pytest.raises(engine.IntegrationError) as caught:
        call(method)
    assert len(provider.requests) == 1
    assert type(caught.value) is engine.ProviderUnavailable
    assert (caught.value.reason, caught.value.retryable) == (ErrorReason.CONNECTION_FAILED, True)


def test_AC_ENG_04_read_503_through_client_is_unavailable() -> None:
    provider = Recorder(lambda request: httpx.Response(503, text="busy"))
    with http_transport(provider.transport), pytest.raises(engine.IntegrationError) as caught:
        call("GET")
    assert len(provider.requests) == 1
    assert type(caught.value) is engine.ProviderUnavailable
    assert caught.value.retryable


def test_AC_ENG_32_write_answered_with_2xx_is_returned() -> None:
    provider = Recorder(lambda request: httpx.Response(201, json={"id": "fake-chg-1"}))
    with http_transport(provider.transport):
        response = call("POST", json={"amount": "10.00"})
    assert (response.status, response.mutating, len(provider.requests)) == (201, True, 1)
