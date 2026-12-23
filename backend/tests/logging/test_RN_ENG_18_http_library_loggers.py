"""The HTTP library writes nothing of a provider request (C-06, RN-ENG-18; SPEC-03 O-20).

``httpx`` logs ``HTTP Request: <method> <URL>`` at INFO and ``httpcore`` every header, the
``Authorization`` one included, at DEBUG. Both are silenced: the engine's own
``integrations.provider_request`` names the request by its route template only.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import timedelta

import httpx
import pytest

from apps.integrations.engine import HttpTimeouts, Operation
from apps.integrations.engine.http import EngineHttpClient
from tests.fakes.engine import http_transport
from tests.logging.conftest import StdoutLog

# What a URL or a header may carry; joined at runtime so no source line spells it whole.
SENTINEL = "-".join(("synthetic", "request", "value"))
SECOND = timedelta(seconds=1)
TIMEOUTS = HttpTimeouts(connect=SECOND, read=SECOND, write=SECOND, pool=SECOND, operation=SECOND)


@pytest.fixture
def root_at_debug() -> Iterator[None]:
    """Every level reaches the handlers, whatever LOG_LEVEL the test settings have."""
    root = logging.getLogger()
    previous = root.level
    root.setLevel(logging.DEBUG)
    yield
    root.setLevel(previous)


@pytest.mark.parametrize("name", ["httpx", "httpcore", "httpcore.http11"])
def test_RN_ENG_18_http_library_loggers_are_silenced(stdout_log: StdoutLog, name: str) -> None:
    logging.getLogger(name).error("HTTP Request: GET https://provider.test/%s", SENTINEL)
    log = stdout_log.read()
    assert (log.out, log.err) == ("", "")


@pytest.mark.usefixtures("root_at_debug")
def test_RN_ENG_18_a_provider_request_leaves_no_url_nor_header(stdout_log: StdoutLog) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": "1"}))
    client = EngineHttpClient("fake", TIMEOUTS)
    with http_transport(transport):
        client.request(
            "GET",
            f"https://provider.test/v1/orders/{SENTINEL}",
            operation=Operation.GET_CHARGE,
            route="/v1/orders/{id}",
            headers={"Authorization": f"Bearer {SENTINEL}"},
        )
    log = stdout_log.read()
    assert SENTINEL not in log.out + log.err
    assert "provider.test" not in log.out + log.err
