"""AC-INT-14 with a real hang: the connection test against a provider that never answers.

``test_connection_test_api.py`` covers AC-INT-14 with the fake's ``UNREACHABLE(timeout)`` script,
which never hangs (H-2 of ``verification.md §8``). Here the adapter really goes to the network,
the way a provider does: a subclass of the fake whose ``_test_connection`` calls the engine's HTTP
client (``EngineHttpClient``, the only way out to the network, T-ENG-29) with its own small
``http_timeouts``, against a local socket that accepts the TCP connection and never says a word
(the probe of ``verification.md §5.6``). The socket is never ``accept``-ed: the kernel's backlog
completes the TCP handshake, so no thread serves it.

The wait is the TLS handshake: the ``ServerHello`` never comes. httpx counts the handshake in the
``connect`` phase, so the engine sees a connect timeout, which it maps to ``connection_failed``
(nothing was sent, ``engine/http/errors.py``), and ``POST …/test-connection/`` answers ``200``
with the result ``connection_error`` (AC-INT-14 asks for that result, not for a reason). The test
measures it: not before the ``connect`` limit (it really waited) and well before the sum of the
phases plus the request's own work. If the limit were ignored, a timer closes the socket after
``SAFETY`` seconds so the suite cannot hang, and the time check fails.

Not covered here: a provider that trickles its answer byte by byte (H-1). The limits are per phase
(httpx), so that one can take longer than their sum; it is a finding of SPEC-03, not of this test.
Values are synthetic.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from datetime import timedelta
from typing import ClassVar

import pytest
from django.core.cache import cache
from django.test import Client

from apps.common.authz.roles import Role
from apps.integrations.engine import ConnectionStatus, HttpTimeouts, Operation
from apps.integrations.engine.http import EngineHttpClient
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_connection_test_api import (
    NAME,
    no_cached_loggers,
    org_a,
    probe,
    stored,
)
from tests.integrations.api.test_webhook_key_regenerate import member
from tests.integrations.services.test_resolve_context import new_integration

__all__ = ["no_cached_loggers", "org_a"]

pytestmark = pytest.mark.django_db

MS = timedelta(milliseconds=1)
TIMEOUTS = HttpTimeouts(
    connect=MS * 300, read=MS * 600, write=MS * 300, pool=MS * 300, operation=MS * 1500
)
CONNECT = TIMEOUTS.connect.total_seconds()
PHASES = sum((TIMEOUTS.connect, TIMEOUTS.read, TIMEOUTS.write, TIMEOUTS.pool), timedelta())
SLACK = 3.0  # the request's own work (first request, database, audit) on a slow CI runner
SAFETY = 15.0  # seconds: past this the socket is closed, so a broken limit cannot hang the suite


class SilentProviderAdapter(FakeAdapter):
    """The fake, except that its connection test goes to ``address`` through the engine's client."""

    http_timeouts: ClassVar[HttpTimeouts | None] = TIMEOUTS
    address: ClassVar[tuple[str, int]] = ("127.0.0.1", 0)

    def _test_connection(self) -> ConnectionStatus:
        host, port = self.address
        client = EngineHttpClient(
            type(self).provider_code, self.http_timeouts, integration_id=self.context.integration_id
        )
        url = f"https://{host}:{port}/v1/me"
        client.request("GET", url, operation=Operation.TEST_CONNECTION, route="/v1/me")
        raise AssertionError("a silent provider cannot answer")


@pytest.fixture
def silent_provider(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, int]]:
    """A listening socket that is never read: it accepts the connection and never answers."""
    world.reset()
    cache.clear()  # the throttle's history
    with socket.create_server(("127.0.0.1", 0), backlog=8) as server:
        safety = threading.Timer(SAFETY, server.close)
        safety.start()
        address = server.getsockname()[:2]
        monkeypatch.setattr(SilentProviderAdapter, "address", address)
        try:
            with registry_override(SilentProviderAdapter):
                yield address
        finally:
            safety.cancel()
    world.reset()
    cache.clear()


def test_AC_INT_14_real_hanging_provider_answers_within_timeout(
    client: Client, org_a: Organization, silent_provider: tuple[str, int]
) -> None:
    integration = new_integration(org_a, NAME)
    admin = member(org_a, Role.ADMIN)

    started = time.monotonic()
    response = probe(client, admin, org_a.id, integration.pk)
    elapsed = time.monotonic() - started

    assert response.status_code == 200, response.content
    assert response.json()["connection_status"] == "connection_error"
    assert response.json()["connection_reason"] == "connection_failed"  # the handshake never ended
    assert stored(integration).connection_status == "connection_error"
    assert CONNECT <= elapsed < PHASES.total_seconds() + SLACK, elapsed
    assert world.operations == []  # nothing else of the fake ran: only the connection test
