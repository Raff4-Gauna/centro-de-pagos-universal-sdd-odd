"""One ``integrations.provider_request`` per request sent, named by its route (SPEC-03 RNF-ENG-02).

Design §3.11: never the URL, its query, a header or a body, of the request or of the answer
(C-06, RN-ENG-18). A request the client refuses before sending is an adapter bug and logs nothing.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from typing import Any

import httpx
import pytest
from structlog.testing import capture_logs

from apps.common.domain.redaction import redact_mapping
from apps.integrations import engine
from apps.integrations.engine import Operation
from apps.integrations.engine.errors import AdapterContractError
from apps.integrations.engine.http import EngineHttpClient
from tests.fakes.engine import http_transport
from tests.integrations.engine.http.helpers import TIMEOUTS, Recorder

REQUEST_EVENT = "integrations.provider_request"
INTEGRATION_ID = uuid.UUID(int=7)
IDEMPOTENCY_KEY = str(uuid.UUID(int=0xABC))
# What the URL, a header or a body may carry; joined at runtime so no source line spells it whole.
SENTINEL = "-".join(("synthetic", "request", "value"))
URL = f"https://provider.test/v1/orders/{SENTINEL}"
ROUTE = "/v1/orders/{id}"

type Event = Mapping[str, Any]


def send(
    provider: Recorder, method: str = "POST", **options: Any
) -> tuple[engine.IntegrationError | None, list[Event]]:
    """The error raised, if any, and the events of one request with a sentinel everywhere."""
    client = EngineHttpClient("fake", TIMEOUTS, integration_id=INTEGRATION_ID)
    failure = None
    with http_transport(provider.transport), capture_logs() as logs:
        try:
            client.request(
                method,
                URL,
                operation=Operation.CREATE_CHARGE,
                route=ROUTE,
                params={"q": SENTINEL},
                headers={"Authorization": f"Bearer {SENTINEL}"},
                json={"payer": SENTINEL} if method != "GET" else None,
                idempotency_key=IDEMPOTENCY_KEY,
                **options,
            )
        except engine.IntegrationError as error:
            failure = error
    return failure, list(logs)


def expected(**fields: Any) -> dict[str, Any]:
    return {
        "event": REQUEST_EVENT,
        "log_level": "info",
        "provider_code": "fake",
        "operation": Operation.CREATE_CHARGE.value,
        "http_method": "POST",
        "route": ROUTE,
        "mutating": True,
        "http_status": 201,
        "duration_ms": 0,
        "outcome": "ok",
        "reason": None,
        "provider_error_code": None,
        "idempotency_key": IDEMPOTENCY_KEY,
        "integration_id": str(INTEGRATION_ID),
    } | fields


def only_request_event(logs: list[Event]) -> dict[str, Any]:
    events = [event for event in logs if event["event"] == REQUEST_EVENT]
    assert len(events) == 1
    assert events[0]["duration_ms"] >= 0
    return {**events[0], "duration_ms": 0}


def answering(status: int) -> Recorder:
    return Recorder(lambda request: httpx.Response(status, text=f"body {SENTINEL}"))


def test_RNF_ENG_02_request_log_has_route_template_only() -> None:
    failure, logs = send(answering(201))
    assert failure is None
    assert only_request_event(logs) == expected()
    assert SENTINEL not in json.dumps(logs)
    assert "provider.test" not in json.dumps(logs)


@pytest.mark.parametrize(
    ("status", "error", "reason"),
    [
        (503, engine.ProviderUnknown, "provider_unknown"),
        (429, engine.ProviderRateLimited, "provider_rate_limited"),
    ],
)
def test_RNF_ENG_02_failed_request_is_a_warning_with_its_reason(
    status: int, error: type[engine.IntegrationError], reason: str
) -> None:
    failure, logs = send(answering(status))
    assert type(failure) is error
    event = only_request_event(logs)
    assert event == expected(
        log_level="warning",
        http_status=status,
        outcome="error",
        reason=reason,
    )
    assert SENTINEL not in json.dumps(logs)


def test_RNF_ENG_02_failure_without_an_answer_has_no_status() -> None:
    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"refused {SENTINEL}", request=request)

    failure, logs = send(Recorder(refused))
    assert isinstance(failure, engine.ProviderUnavailable)
    assert only_request_event(logs) == expected(
        log_level="warning", http_status=None, outcome="error", reason="connection_failed"
    )
    assert SENTINEL not in json.dumps(logs)


def test_RNF_ENG_02_4xx_returned_to_the_adapter_is_logged_as_error() -> None:
    failure, logs = send(answering(404))
    assert failure is None
    assert only_request_event(logs) == expected(
        log_level="warning", http_status=404, outcome="error"
    )


def test_RNF_ENG_02_explicit_mutating_false_for_post_search() -> None:
    failure, logs = send(answering(503), mutating=False)
    assert type(failure) is engine.ProviderUnavailable
    assert only_request_event(logs) == expected(
        log_level="warning",
        mutating=False,
        http_status=503,
        outcome="error",
        reason="provider_unavailable",
    )


def test_RNF_ENG_02_idempotency_key_survives_the_redaction() -> None:
    _, logs = send(answering(201))
    event = only_request_event(logs)
    assert redact_mapping(event)["idempotency_key"] == IDEMPOTENCY_KEY


@pytest.mark.parametrize(
    "route",
    [
        URL,
        "v1/orders/{id}",
        "/v1/orders?id={id}",
        "//provider.test/v1",
        "/v1/orders/payer@example.com",
        "/v1/orders#{id}",
        "/v1/ orders",
        "/" + "a" * 256,
        None,
    ],
    ids=str,
)
def test_RNF_ENG_02_route_must_be_a_path_template(route: Any) -> None:
    provider = answering(201)
    client = EngineHttpClient("fake", TIMEOUTS)
    with (
        http_transport(provider.transport),
        capture_logs() as logs,
        pytest.raises(AdapterContractError) as caught,
    ):
        client.request("GET", URL, operation=Operation.GET_CHARGE, route=route)
    assert (provider.requests, logs) == ([], [])
    assert SENTINEL not in str(caught.value)


@pytest.mark.parametrize("headers", [{"X-Count": 1}, {b"X-Raw": "value"}], ids=["value", "name"])
def test_RN_ENG_20_header_that_is_not_text_is_an_adapter_bug(headers: Any) -> None:
    provider = answering(201)
    client = EngineHttpClient("fake", TIMEOUTS)
    with (
        http_transport(provider.transport),
        capture_logs() as logs,
        pytest.raises(AdapterContractError),
    ):
        client.request("GET", URL, operation=Operation.GET_CHARGE, route=ROUTE, headers=headers)
    assert (provider.requests, logs) == ([], [])


def test_RNF_ENG_02_idempotency_key_must_be_text() -> None:
    provider = answering(201)
    client = EngineHttpClient("fake", TIMEOUTS)
    key: Any = 7
    with (
        http_transport(provider.transport),
        capture_logs() as logs,
        pytest.raises(AdapterContractError),
    ):
        client.request(
            "POST", URL, operation=Operation.CREATE_CHARGE, route=ROUTE, idempotency_key=key
        )
    assert (provider.requests, logs) == ([], [])


def test_RNF_ENG_02_write_timeout_is_logged_without_status() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout(f"timed out {SENTINEL}", request=request)

    failure, logs = send(Recorder(slow))
    assert isinstance(failure, engine.ProviderUnknown)
    assert only_request_event(logs) == expected(
        log_level="warning", http_status=None, outcome="error", reason="timeout"
    )
    assert SENTINEL not in json.dumps(logs)


@pytest.mark.parametrize("status", [101, 302])
def test_RNF_ENG_02_answer_that_is_not_2xx_is_an_error(status: int) -> None:
    failure, logs = send(answering(status))
    assert failure is None
    assert only_request_event(logs) == expected(
        log_level="warning", http_status=status, outcome="error"
    )


def test_RNF_ENG_02_answer_headers_are_not_logged() -> None:
    provider = Recorder(
        lambda request: httpx.Response(201, headers={"X-Echo": SENTINEL}, json={"id": "1"})
    )
    failure, logs = send(provider)
    assert failure is None
    assert only_request_event(logs) == expected()
    assert SENTINEL not in json.dumps(logs)
