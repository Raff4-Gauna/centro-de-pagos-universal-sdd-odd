"""What the tests of the engine's HTTP client share."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import httpx

from apps.integrations.engine import HttpTimeouts, Operation
from apps.integrations.engine.http import EngineHttpClient, EngineResponse

URL = "https://provider.test/v1/charges/fake-chg-1"
SECOND = timedelta(seconds=1)
TIMEOUTS = HttpTimeouts(
    connect=SECOND, read=SECOND * 2, write=SECOND * 3, pool=SECOND * 4, operation=SECOND * 10
)


class Recorder:
    """A mock transport that answers with ``answer`` and keeps every request it got."""

    def __init__(self, answer: Callable[[httpx.Request], httpx.Response]) -> None:
        self.requests: list[httpx.Request] = []
        self.answer = answer
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer(request)


def call(method: str = "GET", url: str = URL, **options: Any) -> EngineResponse:
    client = EngineHttpClient("fake", TIMEOUTS)
    return client.request(
        method, url, operation=Operation.GET_CHARGE, route="/v1/charges/{id}", **options
    )
