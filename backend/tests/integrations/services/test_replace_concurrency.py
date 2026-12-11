"""Races of a credential replacement (``services/replace_credentials.py``; T-INT-31).

Threads, each with its own connection and transaction, as two requests or a request and a task
have (design.md §4.3). The replacement is held inside its transaction right after its one
``UPDATE`` of the set, until the test lets it go: the order is forced, not hoped for.
``transaction=True`` because the rows have to be committed for the other connections to see them.

- AC-INT-09 (RN-INT-06): a resolution that runs meanwhile gets J1 whole (MVCC, the row is not yet
  committed), and after the commit J2 whole; never fields of both.
- RN-INT-06: a second admin who tested on J1 waits on the lock, finds the version the first one
  wrote and gets ``409 conflict``; only the first set stays, with one event.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import structlog
from django.db import connection
from rest_framework.exceptions import APIException

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import SystemReason, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.locks import system_context
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import ConnectionResult, ConnectionStatus, Operation
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.services import replace_credentials as service
from apps.integrations.services.resolve_context import resolve_integration_context
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

REPLACED = IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REPLACED
NAME = "Cuenta 1"
ACCOUNT_X = "fake-acct-equis"
J2 = {"api_token": "fake-juego-dos", "webhook_secret": "fake-avisos-dos"}
J3 = {"api_token": "fake-juego-tres", "webhook_secret": "fake-avisos-tres"}
PATIENCE = 20.0


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


class Replacement(threading.Thread):
    """One ``replace_credentials`` in its own thread, connection and transaction."""

    def __init__(self, ctx: TenantContext, integration_id: uuid.UUID, values: dict[str, str]):
        super().__init__(daemon=True)
        self.ctx, self.integration_id, self.values = ctx, integration_id, values
        self.error: BaseException | None = None

    def run(self) -> None:
        try:
            with tenant_scope(self.ctx):
                service.replace_credentials(self.ctx, self.integration_id, credentials=self.values)
        except BaseException as error:  # handed to the test, which asserts on it
            self.error = error
        finally:
            connection.close()


class Hold:
    """Holds ``thread`` inside its transaction when it emits ``credentials_replaced``.

    The event is recorded after the ``UPDATE`` of the set, so the row is written and locked but
    not committed while the thread waits.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.thread: threading.Thread | None = None
        self.written, self.release = threading.Event(), threading.Event()
        real: Callable[..., Any] = service.record_event

        def held(action: IntegrationsAuditAction, **kwargs: Any) -> Any:
            event = real(action, **kwargs)
            if action == REPLACED and threading.current_thread() is self.thread:
                self.written.set()
                assert self.release.wait(PATIENCE)
            return event

        monkeypatch.setattr(service, "record_event", held)


def connected_with_x() -> tuple[Integration, Organization]:
    organization = new_org("A")
    integration = new_integration(
        organization, NAME, account_id=ACCOUNT_X, connection_status="connected"
    )
    return integration, organization


def resolved(integration: Integration) -> dict[str, str]:
    """The secret fields a task resolves now, in its own transaction."""
    ctx = system_context(integration.organization_id, SystemReason.WEBHOOK)
    with tenant_scope(ctx):
        context = resolve_integration_context(ctx, integration.pk, operation="get_charge")
    return {name: context.credentials.get(name) for name in ("api_token", "webhook_secret")}


def stored_set(integration: Integration) -> CredentialSet:
    return CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)


def wait_for_a_blocked_backend() -> bool:
    """True once another backend of this database waits on a lock."""
    deadline = time.monotonic() + PATIENCE
    while time.monotonic() < deadline:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE datname = current_database() AND wait_event_type = 'Lock'"
            )
            if cursor.fetchone()[0]:
                return True
        time.sleep(0.02)
    return False


def connected_x() -> ConnectionStatus:
    return ConnectionStatus(ConnectionResult.CONNECTED, account_id=ACCOUNT_X)


def test_AC_INT_09_concurrent_resolution_sees_j1_or_j2_whole(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    integration, organization = connected_with_x()
    ctx = admin_of(organization)
    j1 = secrets_of(NAME)
    hold = Hold(monkeypatch)
    seen: list[dict[str, str]] = []
    stop = threading.Event()

    def keep_resolving() -> None:
        try:
            while not stop.is_set():
                seen.append(resolved(integration))
        finally:
            connection.close()

    reader = threading.Thread(target=keep_resolving, daemon=True)
    world.script(Operation.TEST_CONNECTION, connected_x())
    replacement = Replacement(ctx, integration.pk, J2)
    hold.thread = replacement
    reader.start()
    replacement.start()
    try:
        assert hold.written.wait(PATIENCE)
        assert resolved(integration) == j1  # written, not committed: J1 whole
    finally:
        hold.release.set()
        replacement.join(PATIENCE)
    assert replacement.error is None
    assert resolved(integration) == J2  # committed: J2 whole
    stop.set()
    reader.join(PATIENCE)

    assert seen
    assert all(each in (j1, J2) for each in seen)  # never a mix
    assert stored_set(integration).version == 2
    [event] = [event for event in recorded.events if event.action == REPLACED]
    assert event.metadata == {"integration_id": str(integration.pk), "version": 2}
    assert all(value not in repr(event) for value in [*j1.values(), *J2.values()])


def test_RN_INT_06_two_admins_second_gets_conflict(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    integration, organization = connected_with_x()
    first_admin, second_admin = admin_of(organization), admin_of(organization)
    hold = Hold(monkeypatch)
    world.script(Operation.TEST_CONNECTION, connected_x())
    world.script(Operation.TEST_CONNECTION, connected_x())
    first = Replacement(first_admin, integration.pk, J2)
    second = Replacement(second_admin, integration.pk, J3)
    hold.thread = first
    first.start()
    try:
        assert hold.written.wait(PATIENCE)
        second.start()  # it reads version 1 and tests J3 while the first holds the lock
        assert wait_for_a_blocked_backend()
    finally:
        hold.release.set()
        first.join(PATIENCE)
        second.join(PATIENCE)

    assert first.error is None
    assert isinstance(second.error, APIException)
    assert (second.error.status_code, second.error.get_codes()) == (409, "conflict")
    assert resolved(integration) == J2
    assert stored_set(integration).version == 2
    assert [event.action for event in recorded.events] == [REPLACED]
    assert sum(1 for op in world.operations if op.operation is Operation.TEST_CONNECTION) == 2
