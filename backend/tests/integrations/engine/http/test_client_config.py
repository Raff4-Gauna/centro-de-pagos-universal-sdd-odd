"""How the engine's client is built and what it sends and reads (SPEC-03 ADR-0013, design §7)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

import httpx
import pytest

from apps.integrations import engine
from apps.integrations.engine import ErrorReason
from apps.integrations.engine.http import EngineHttpClient, client
from tests.fakes.engine import http_transport
from tests.integrations.engine.http.helpers import TIMEOUTS, URL, Recorder, call

MIB = client.MAX_BODY


async def chunks(*parts: bytes) -> AsyncIterator[bytes]:
    """A streamed body (no ``Content-Length``); the client reads asynchronously (design §3.13)."""
    for part in parts:
        yield part


def ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"id": "fake-chg-1", "secret_field": "fake-body-value"})


@pytest.mark.parametrize("timeouts", [None, "1s", {"read": 1}])
def test_AC_ENG_08_client_without_timeouts_fails(timeouts: Any) -> None:
    with pytest.raises(engine.EngineConfigurationError):
        EngineHttpClient("fake", timeouts)


def test_RNF_ENG_01_timeouts_reach_the_request() -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport):
        answer = call()
    assert provider.requests[0].extensions["timeout"] == {
        "connect": 1.0,
        "read": 2.0,
        "write": 3.0,
        "pool": 4.0,
    }
    assert (answer.status, answer.json(), answer.mutating) == (
        200,
        ok(provider.requests[0]).json(),
        False,
    )


def test_RN_ENG_07_redirects_not_followed() -> None:
    elsewhere = "https://elsewhere.test/steal"
    provider = Recorder(lambda request: httpx.Response(302, headers={"Location": elsewhere}))
    with http_transport(provider.transport):
        answer = call("POST", headers={"Authorization": "Bearer fake-token"})
    assert answer.status == 302
    assert [str(request.url) for request in provider.requests] == [URL]


def test_RN_ENG_07_4xx_is_returned_for_the_adapter() -> None:
    provider = Recorder(lambda request: httpx.Response(404, json={"code": "not_found"}))
    with http_transport(provider.transport):
        answer = call()
    assert (answer.status, answer.json()) == (404, {"code": "not_found"})


@pytest.mark.parametrize("size", [MIB + 1, MIB * 3])
@pytest.mark.parametrize("declared", [True, False])
def test_RN_ENG_18_body_over_1_mib_is_response_unreadable(size: int, declared: bool) -> None:
    def big(request: httpx.Request) -> httpx.Response:
        body = b"x" * size
        if declared:
            return httpx.Response(200, content=body)
        return httpx.Response(200, content=chunks(body[:MIB], body[MIB:]))  # no content-length

    provider = Recorder(big)
    for mutating, expected in ((False, engine.ProviderUnavailable), (True, engine.ProviderUnknown)):
        with http_transport(provider.transport), pytest.raises(engine.IntegrationError) as caught:
            call("POST", mutating=mutating)
        assert (type(caught.value), caught.value.reason) == (
            expected,
            ErrorReason.RESPONSE_UNREADABLE,
        )


def test_RN_ENG_18_body_of_exactly_1_mib_is_read() -> None:
    provider = Recorder(lambda request: httpx.Response(200, content=b"x" * MIB))
    with http_transport(provider.transport):
        assert len(call().content) == MIB


def test_RN_ENG_18_body_that_is_not_json_is_response_unreadable() -> None:
    provider = Recorder(lambda request: httpx.Response(200, text="<html>fake-body-value</html>"))
    with http_transport(provider.transport):
        answer = call("POST")
    with pytest.raises(engine.ProviderUnknown) as caught:
        answer.json()
    assert caught.value.reason is ErrorReason.RESPONSE_UNREADABLE
    assert caught.value.__context__ is None


def test_RN_ENG_18_engine_response_repr_has_no_body() -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport):
        answer = call(headers={"Authorization": "Bearer fake-token"})
    assert repr(answer) == "EngineResponse(status=200)"
    assert "fake-body-value" not in f"{answer!r} {answer!s}"


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", "http://provider.test/v1/charges"),  # no TLS
        ("GET", "ftp://provider.test/v1/charges"),
        ("GET", "https://"),
        ("GET", "not a url"),
        ("HEAD", URL),
        ("get", URL),
    ],
)
def test_RN_ENG_20_bad_request_is_an_adapter_bug_and_nothing_is_sent(method: str, url: str) -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport), pytest.raises(engine.AdapterContractError) as caught:
        call(method, url)
    assert provider.requests == []
    assert url not in str(caught.value)
    assert caught.value.__context__ is None


def test_RN_ENG_20_operation_must_be_an_operation() -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport), pytest.raises(engine.AdapterContractError):
        EngineHttpClient("fake", TIMEOUTS).request("GET", URL, operation="get_charge", route="/")  # type: ignore[arg-type]
    assert provider.requests == []


def test_RN_ENG_20_only_the_adapter_headers_are_sent() -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport):
        call(headers={"X-Fake": "1", "accept-encoding": "gzip"}, params={"q": "a b"})
    sent = provider.requests[0]
    assert "authorization" not in sent.headers
    assert sent.headers["x-fake"] == "1"
    assert sent.headers.get_list("accept-encoding") == ["identity"]  # whatever its case
    assert sent.url.params["q"] == "a b"


def test_RN_ENG_07_client_verifies_tls_and_ignores_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[dict[str, Any]] = []
    real = httpx.AsyncClient

    def spy(**options: Any) -> httpx.AsyncClient:
        built.append(options)
        return real(**options)

    monkeypatch.setattr(httpx, "AsyncClient", spy)
    provider = Recorder(ok)
    with http_transport(provider.transport):
        call()
    assert len(built) == 1
    assert (built[0]["trust_env"], built[0]["follow_redirects"]) == (False, False)
    assert built[0].get("verify", True) is True  # no proxies, .netrc nor certificates from env


def test_RN_ENG_07_mutating_comes_from_the_method_unless_set() -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport):
        assert [call(method).mutating for method in ("GET", "POST", "PUT", "PATCH", "DELETE")] == [
            False,
            True,
            True,
            True,
            True,
        ]
        assert call("POST", mutating=False, json={"q": 1}).mutating is False
    assert provider.requests[-1].read() == b'{"q":1}'


def test_RN_ENG_14_json_numbers_with_a_fraction_are_decimal() -> None:
    body = b'{"amount": 12345678901234567890.10, "count": 3}'
    provider = Recorder(lambda request: httpx.Response(200, content=body))
    with http_transport(provider.transport):
        decoded = call().json()
    assert decoded == {"amount": Decimal("12345678901234567890.10"), "count": 3}
    assert type(decoded["amount"]) is Decimal


@pytest.mark.parametrize(
    "body",
    [b"[" * 100_000, b'{"amount": NaN}', b'{"amount": Infinity}', b"\xff"],
)
def test_RN_ENG_18_unreadable_json_is_response_unreadable(body: bytes) -> None:
    provider = Recorder(lambda request: httpx.Response(200, content=body))
    with http_transport(provider.transport):
        answer = call()
    with pytest.raises(engine.ProviderUnavailable) as caught:
        answer.json()
    assert caught.value.reason is ErrorReason.RESPONSE_UNREADABLE


def test_RN_ENG_18_broken_compressed_body_is_response_unreadable() -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Encoding": "gzip"}, content=b"not gzip")

    provider = Recorder(broken)
    with http_transport(provider.transport), pytest.raises(engine.ProviderUnknown) as caught:
        call("POST")
    assert caught.value.reason is ErrorReason.RESPONSE_UNREADABLE
    assert caught.value.__context__ is None


def test_RN_ENG_18_declared_size_over_1_mib_is_not_read() -> None:
    async def never() -> AsyncIterator[bytes]:
        raise AssertionError("the body was read")
        yield b""

    declared = {"Content-Length": str(MIB + 1)}
    provider = Recorder(lambda request: httpx.Response(200, headers=declared, content=never()))
    with http_transport(provider.transport), pytest.raises(engine.ProviderUnavailable) as caught:
        call()
    assert caught.value.reason is ErrorReason.RESPONSE_UNREADABLE


@pytest.mark.parametrize(
    "options",
    [
        {"url": "https://[::1/x"},
        {"headers": {"X-Fake": "ñ"}},
        {"json": {"amount": Decimal("1.00")}},  # the adapter decides how to write money
        {"headers": {"X-Fake": "a\r\nX-Other: b"}},
        {"headers": {"X-Fake\r\nX-Other": "b"}},
    ],
)
def test_RN_ENG_20_request_httpx_cant_build_is_an_adapter_bug(options: dict[str, Any]) -> None:
    provider = Recorder(ok)
    with http_transport(provider.transport), pytest.raises(engine.AdapterContractError) as caught:
        call(**options)
    assert caught.value.__context__ is None
