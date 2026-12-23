"""The engine's client under the total limit of the operation (SPEC-03 design §3.13, ADR-0014).

AC-ENG-35, RNF-ENG-01, RN-ENG-05 (Q-326 a), Q-335 a)), RN-ENG-11. The client reads the limit of
the operation, never sends a request once it passed and cuts the one in flight when it passes; the
conversion of a retryable error after a write is the template method's (``run_hook``), tested here
end to end through the client. No real wait over ~1 s: the limits are small, and "the limit was
used up" is a clock the transport moves forward (``deadline.monotonic``).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta
from typing import Any, ClassVar

import httpx
import pytest
from structlog.testing import capture_logs

from apps.integrations.engine import (
    AdapterContractError,
    ErrorReason,
    HttpTimeouts,
    IntegrationError,
    Operation,
    ProviderRateLimited,
    ProviderRef,
    ProviderUnavailable,
    ProviderUnknown,
    deadline,
)
from apps.integrations.engine.http import EngineHttpClient
from tests.fakes.engine import http_transport
from tests.integrations.engine.stubs import HttpStub

REF = ProviderRef("pay-1")
URL = "https://provider.test/v1/charges/1"
LIMIT = 0.3  # seconds: the total limit of the tests that really wait
TOLERANCE = 0.5  # seconds over the limit: loop, client and log on a slow runner
REQUEST_EVENT = "integrations.provider_request"
SECOND = timedelta(seconds=1)

type Answer = Callable[[httpx.Request], Awaitable[httpx.Response]]


class Limited(HttpStub):
    """``HttpStub`` with a limit of ``LIMIT`` and phases of 1 s: only the limit can cut first."""

    http_timeouts: ClassVar[HttpTimeouts | None] = HttpTimeouts(
        connect=SECOND, read=SECOND, write=SECOND, pool=SECOND, operation=SECOND * LIMIT
    )


class Provider:
    """A mock transport that answers each request with the next of ``answers`` and keeps it."""

    def __init__(self, *answers: Answer) -> None:
        self.requests: list[httpx.Request] = []
        self.answers = list(answers)
        self.transport = httpx.MockTransport(self._handle)

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return await self.answers[len(self.requests) - 1](request)


def status(code: int, **options: Any) -> Answer:
    async def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(code, **options)

    return answer


def failing(error: type[httpx.TransportError]) -> Answer:
    async def answer(request: httpx.Request) -> httpx.Response:
        raise error("failed", request=request)

    return answer


def slow(seconds: float) -> Answer:
    async def answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(seconds)
        return httpx.Response(200, json={})

    return answer


async def drip() -> AsyncIterator[bytes]:
    """A body that never ends: one byte every 0.05 s, well within the 1 s ``read`` phase."""
    while True:
        await asyncio.sleep(0.05)
        yield b"x"


async def dripping(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=drip())


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The clock of the operation's limit; ``used_up`` moves it past any limit."""
    now = [1000.0]
    monkeypatch.setattr(deadline, "monotonic", lambda: now[0])
    return now


def used_up(clock: list[float], code: int = 201) -> Answer:
    async def answer(request: httpx.Request) -> httpx.Response:
        clock[0] += 3600
        return httpx.Response(code, json={})

    return answer


def get_charge(adapter: HttpStub, provider: Provider) -> IntegrationError:
    with http_transport(provider.transport), pytest.raises(IntegrationError) as caught:
        adapter.get_charge(REF)
    return caught.value


def timed(adapter: HttpStub, provider: Provider) -> tuple[IntegrationError, float]:
    started = time.monotonic()
    error = get_charge(adapter, provider)
    return error, time.monotonic() - started


def assert_unknown(error: IntegrationError, reason: ErrorReason) -> None:
    assert type(error) is ProviderUnknown
    assert (error.reason, error.retryable) == (reason, False)
    assert not hasattr(error, "retry_after")
    assert error.__context__ is None


def test_AC_ENG_35_dripping_read_ends_at_operation_deadline() -> None:
    error, elapsed = timed(Limited("GET"), Provider(dripping))
    assert elapsed <= LIMIT + TOLERANCE
    assert type(error) is ProviderUnavailable
    assert (error.reason, error.retryable) == (ErrorReason.TIMEOUT, True)


def test_AC_ENG_35_dripping_write_is_unknown_with_one_request() -> None:
    provider = Provider(dripping)
    error, elapsed = timed(Limited("POST"), provider)
    assert elapsed <= LIMIT + TOLERANCE
    assert_unknown(error, ErrorReason.TIMEOUT)
    assert len(provider.requests) == 1


def test_AC_ENG_35_deadline_during_read_after_write_is_unknown() -> None:
    # Row 3 after a write: the client raises a retryable timeout; ``run_hook`` converts it.
    provider = Provider(status(201, json={}), dripping)
    with capture_logs() as logs:
        error, elapsed = timed(Limited("POST", "GET"), provider)
    assert elapsed <= LIMIT + TOLERANCE
    assert [request.method for request in provider.requests] == ["POST", "GET"]
    assert_unknown(error, ErrorReason.TIMEOUT)
    read = [log for log in logs if log["event"] == REQUEST_EVENT][-1]
    assert (read["http_method"], read["outcome"], read["reason"]) == ("GET", "error", "timeout")


def test_AC_ENG_35_dripping_headers_also_cut() -> None:
    error, elapsed = timed(Limited("GET"), Provider(slow(5)))
    assert elapsed <= LIMIT + TOLERANCE
    assert (type(error), error.reason) == (ProviderUnavailable, ErrorReason.TIMEOUT)


def test_RNF_ENG_01_deadline_during_connect_of_write_is_unknown() -> None:
    received: list[httpx.Request] = []

    class Connecting(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(5)  # the connection never completes within the limit
            received.append(request)
            return httpx.Response(201)

    started = time.monotonic()
    with http_transport(Connecting()), pytest.raises(IntegrationError) as caught:
        Limited("POST").get_charge(REF)
    assert time.monotonic() - started <= LIMIT + TOLERANCE
    assert_unknown(caught.value, ErrorReason.TIMEOUT)  # never ``connection_failed``
    assert received == []


def test_RNF_ENG_01_declared_connect_timeout_is_connection_failed() -> None:
    error = get_charge(HttpStub("POST"), Provider(failing(httpx.ConnectTimeout)))
    assert type(error) is ProviderUnavailable
    assert (error.reason, error.retryable) == (ErrorReason.CONNECTION_FAILED, True)


def test_AC_ENG_35_exhausted_deadline_after_read_never_sent(clock: list[float]) -> None:
    provider = Provider(used_up(clock, 200), status(200))
    error = get_charge(HttpStub("GET", "GET"), provider)
    assert len(provider.requests) == 1
    assert type(error) is ProviderUnavailable
    assert (error.reason, error.retryable) == (ErrorReason.CONNECTION_FAILED, True)


@pytest.mark.parametrize("second", ["GET", "POST"])
def test_AC_ENG_35_exhausted_deadline_after_write_is_unknown(
    clock: list[float], second: str
) -> None:
    provider = Provider(used_up(clock), status(200))
    error = get_charge(HttpStub("POST", second), provider)
    assert [request.method for request in provider.requests] == ["POST"]
    assert_unknown(error, ErrorReason.TIMEOUT)


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout])
def test_AC_ENG_35_connect_error_after_write_is_unknown(
    failure: type[httpx.TransportError],
) -> None:
    provider = Provider(status(201, json={}), failing(failure))
    error = get_charge(HttpStub("POST", "GET"), provider)
    assert len(provider.requests) == 2
    assert_unknown(error, ErrorReason.TIMEOUT)


async def _broken_gzip(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, headers={"Content-Encoding": "gzip"}, content=b"not gzip")


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (status(503, text="busy"), ErrorReason.PROVIDER_UNKNOWN),
        (status(429, headers={"Retry-After": "7"}), ErrorReason.PROVIDER_UNKNOWN),
        (failing(httpx.ReadTimeout), ErrorReason.TIMEOUT),
        (_broken_gzip, ErrorReason.RESPONSE_UNREADABLE),
    ],
    ids=["503", "429", "read-timeout", "unreadable"],
)
def test_AC_ENG_35_retryable_after_write_is_unknown(answer: Answer, reason: ErrorReason) -> None:
    provider = Provider(status(201, json={}), answer)
    error = get_charge(HttpStub("POST", "GET"), provider)
    assert len(provider.requests) == 2
    assert_unknown(error, reason)


def test_AC_ENG_35_invalid_json_decoded_after_write_is_unknown() -> None:
    provider = Provider(status(201, json={}), status(200, text="<html>fake-body-value</html>"))
    error = get_charge(HttpStub("POST", "GET", decode=True), provider)
    assert len(provider.requests) == 2
    assert_unknown(error, ErrorReason.RESPONSE_UNREADABLE)


@pytest.mark.parametrize(
    "raised",
    [
        ProviderUnavailable(provider_code="stub"),
        ProviderRateLimited(provider_code="stub", retry_after=SECOND * 7),
    ],
    ids=["unavailable", "rate-limited"],
)
def test_AC_ENG_35_adapter_raised_retryable_after_write_is_unknown(
    raised: IntegrationError,
) -> None:
    provider = Provider(status(201, json={}), status(200, json={}))
    error = get_charge(HttpStub("POST", "GET", then=raised), provider)
    assert len(provider.requests) == 2
    assert_unknown(error, ErrorReason.PROVIDER_UNKNOWN)


def test_AC_ENG_35_first_write_429_or_5xx_not_converted() -> None:
    limited = get_charge(HttpStub("POST"), Provider(status(429, headers={"Retry-After": "7"})))
    assert type(limited) is ProviderRateLimited
    assert (limited.retry_after, limited.retryable) == (SECOND * 7, True)
    busy = get_charge(HttpStub("POST"), Provider(status(503)))  # Q-326 a), not the conversion
    assert type(busy) is ProviderUnknown
    assert (busy.reason, busy.retryable) == (ErrorReason.PROVIDER_UNKNOWN, False)


def test_AC_ENG_35_nested_write_then_outer_503_is_unknown() -> None:
    provider = Provider(status(201, json={}), status(503))
    error = get_charge(HttpStub("POST", "GET", nested=True), provider)
    assert [request.method for request in provider.requests] == ["POST", "GET"]
    assert_unknown(error, ErrorReason.PROVIDER_UNKNOWN)


def test_RN_ENG_05_retryable_before_any_write_unchanged() -> None:
    error = get_charge(HttpStub("GET", "GET"), Provider(status(200, json={}), status(503)))
    assert type(error) is ProviderUnavailable
    assert (error.reason, error.retryable) == (ErrorReason.PROVIDER_UNAVAILABLE, True)


def test_RNF_ENG_01_write_not_sent_does_not_mark() -> None:
    provider = Provider(failing(httpx.ConnectError), failing(httpx.ConnectError))
    error = get_charge(HttpStub("POST", "GET", keep_going=True), provider)
    assert len(provider.requests) == 2
    assert type(error) is ProviderUnavailable
    assert error.reason is ErrorReason.CONNECTION_FAILED


def test_RNF_ENG_01_client_outside_operation_uses_operation_timeout() -> None:
    timeouts = Limited.http_timeouts
    assert deadline.remaining() is None
    started = time.monotonic()
    with http_transport(Provider(slow(5)).transport), pytest.raises(ProviderUnavailable) as caught:
        EngineHttpClient("stub", timeouts).request(
            "GET", URL, operation=Operation.GET_CHARGE, route="/v1/charges/{id}"
        )
    assert time.monotonic() - started <= LIMIT + TOLERANCE
    assert caught.value.reason is ErrorReason.TIMEOUT


def test_RNF_ENG_01_loop_closed_without_pending_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    loops: list[asyncio.AbstractEventLoop] = []
    real = asyncio.new_event_loop

    def spy() -> asyncio.AbstractEventLoop:
        loops.append(real())
        return loops[-1]

    left: list[asyncio.Task[None]] = []
    closed: list[bool] = []

    async def body() -> AsyncIterator[bytes]:
        try:
            async for chunk in drip():
                yield chunk
        finally:
            closed.append(True)

    async def leaking(request: httpx.Request) -> httpx.Response:
        left.append(asyncio.ensure_future(asyncio.sleep(60)))  # a task nobody awaits
        return httpx.Response(200, content=body())

    monkeypatch.setattr(asyncio, "new_event_loop", spy)
    error = get_charge(Limited("GET"), Provider(leaking))
    assert error.reason is ErrorReason.TIMEOUT
    assert len(loops) == 1
    assert loops[0].is_closed()
    assert asyncio.all_tasks(loops[0]) == set()
    assert left[0].cancelled()
    assert closed == [True]


def test_RNF_ENG_01_running_event_loop_is_adapter_contract_error() -> None:
    provider = Provider(status(200, json={}))

    async def from_async_code() -> None:
        HttpStub("GET").get_charge(REF)

    with http_transport(provider.transport), pytest.raises(AdapterContractError):
        asyncio.run(from_async_code())
    assert provider.requests == []


def test_RNF_ENG_02_deadline_request_is_logged(clock: list[float]) -> None:
    provider = Provider(used_up(clock, 200), status(200))
    with capture_logs() as logs:
        get_charge(HttpStub("GET", "GET"), provider)
    requests = [entry for entry in logs if entry["event"] == REQUEST_EVENT]
    assert len(requests) == 2
    second = requests[1]
    assert (second["http_status"], second["outcome"], second["reason"], second["route"]) == (
        None,
        "error",
        "connection_failed",
        "/v1/charges/{id}",
    )
    assert URL not in repr(logs)
    assert "provider.test" not in repr(logs)
