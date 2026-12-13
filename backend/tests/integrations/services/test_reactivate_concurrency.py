"""Races of reactivating a disconnected integration (``integration_lifecycle.py``; T-INT-34).

Threads, each with its own connection and transaction, as two requests have (design.md §4.3). A
request is held at a fixed point until the test lets it go, so the order is forced, not hoped for.
``transaction=True`` because the rows have to be committed for the other connections to see them.

- RN-INT-06: of two reactivations the second waits on the lock, finds the integration active and
  gets ``409 conflict``; only the first set stays, with one event.
- Reactivated and disconnected again while a set was being tested: it is disconnected as before,
  but not the same disconnection, so ``409 conflict`` too.
- RN-INT-06 and De #251: a replacement that was testing J2 on J1 (version 1) when the integration
  was disconnected and reactivated with J3 (version 1 again) gets ``409 conflict`` and J3 stays:
  the set is compared by its id and its version, not by its version alone.
- AC-INT-45: an on-demand test of J1 whose answer arrives after the integration was disconnected
  and reactivated with J3, saved without confirming the account, is discarded (``409 conflict``):
  J1's answer neither confirms the account for J3 nor makes it usable.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection
from rest_framework.exceptions import APIException

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import ErrorReason, Operation
from apps.integrations.models import Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.services import integration_lifecycle, writes
from apps.integrations.services.replace_credentials import replace_credentials
from apps.integrations.services.test_connection import run_manual_connection_test
from tests.integrations.services.test_manual_connection_test import admin_of, unreachable
from tests.integrations.services.test_reactivate_disconnected import (
    J2,
    J3,
    disconnected,
    reactivate,
    set_exists,
)
from tests.integrations.services.test_replace_concurrency import (
    PATIENCE,
    connected_with_x,
    connected_x,
    fake_registered,
    no_cached_loggers,
    recorded,
    resolved,
    stored_set,
    wait_for_a_blocked_backend,
)
from tests.integrations.services.test_replace_credentials import stored
from tests.tenancy.locking import new_org

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

_A = IntegrationsAuditAction


class Request(threading.Thread):
    """One service call in its own thread, connection and transaction."""

    def __init__(self, ctx: TenantContext, call: Callable[[], object]) -> None:
        super().__init__(daemon=True)
        self.ctx, self.call = ctx, call
        self.error: BaseException | None = None

    def run(self) -> None:
        try:
            with tenant_scope(self.ctx):
                self.call()
        except BaseException as error:  # handed to the test, which asserts on it
            self.error = error
        finally:
            connection.close()


class Hold:
    """Holds ``thread`` after its next call to ``owner.name`` returns, until ``release``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, owner: Any, name: str) -> None:
        self.thread: threading.Thread | None = None
        self.reached, self.release = threading.Event(), threading.Event()
        real: Callable[..., Any] = getattr(owner, name)

        def held(*args: Any, **kwargs: Any) -> Any:
            result = real(*args, **kwargs)
            if threading.current_thread() is self.thread and not self.reached.is_set():
                self.reached.set()
                assert self.release.wait(PATIENCE)
            return result

        monkeypatch.setattr(owner, name, held)


def reactivation(ctx: TenantContext, integration: Integration, values: dict[str, str]) -> Request:
    return Request(ctx, lambda: reactivate(ctx, integration, values))


def disconnect(ctx: TenantContext, integration: Integration) -> None:
    with tenant_scope(ctx):
        integration_lifecycle.disconnect_integration(ctx, integration.pk)


def assert_conflict(error: BaseException | None) -> None:
    assert isinstance(error, APIException)
    assert (error.status_code, error.get_codes()) == (409, "conflict")


def test_RN_INT_06_two_reactivations_second_gets_conflict(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = disconnected(organization)
    first = reactivation(admin_of(organization), integration, J2)
    second = reactivation(admin_of(organization), integration, J3)
    for _ in range(2):
        world.script(Operation.TEST_CONNECTION, connected_x())
    # Its event is recorded with the row and the set written, not committed, and the lock held.
    hold = Hold(monkeypatch, integration_lifecycle, "record_event")
    hold.thread = first
    first.start()
    try:
        assert hold.reached.wait(PATIENCE)
        second.start()  # it reads it disconnected and tests J3 while the first holds the lock
        assert wait_for_a_blocked_backend()
    finally:
        hold.release.set()
        first.join(PATIENCE)
        second.join(PATIENCE)

    assert first.error is None
    assert_conflict(second.error)
    assert stored(integration).status == "active"
    assert resolved(integration) == J2
    assert [event.action for event in recorded.events] == [
        _A.INTEGRATION_REACTIVATED,
        _A.INTEGRATION_CONNECTION_STATUS_CHANGED,
    ]


def test_RN_INT_06_reactivated_and_disconnected_meanwhile_is_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    organization = new_org("A")
    integration = disconnected(organization)
    other_admin = admin_of(organization)
    hold = Hold(monkeypatch, writes, "run_connection_test")
    held = hold.thread = reactivation(admin_of(organization), integration, J2)
    for _ in range(2):
        world.script(Operation.TEST_CONNECTION, connected_x())
    held.start()
    try:
        assert hold.reached.wait(PATIENCE)  # J2 tested, nothing written
        reactivate(other_admin, integration, J3)
        disconnect(other_admin, integration)
    finally:
        hold.release.set()
        held.join(PATIENCE)

    assert_conflict(held.error)
    assert stored(integration).status == "disconnected"
    assert not set_exists(integration)


def test_RN_INT_06_replacement_never_lands_on_a_set_reactivated_meanwhile(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    integration, organization = connected_with_x()
    replacing, other_admin = admin_of(organization), admin_of(organization)
    old_set = stored_set(integration)
    hold = Hold(monkeypatch, writes, "run_connection_test")
    held = hold.thread = Request(
        replacing, lambda: replace_credentials(replacing, integration.pk, credentials=J2)
    )
    for _ in range(2):
        world.script(Operation.TEST_CONNECTION, connected_x())
    held.start()
    try:
        assert hold.reached.wait(PATIENCE)  # J2 tested against J1, version 1
        disconnect(other_admin, integration)
        reactivate(other_admin, integration, J3)
    finally:
        hold.release.set()
        held.join(PATIENCE)

    assert_conflict(held.error)
    new_set = stored_set(integration)
    assert (old_set.version, new_set.version) == (1, 1)  # the version alone says nothing changed
    assert new_set.pk != old_set.pk
    assert resolved(integration) == J3
    assert _A.INTEGRATION_CREDENTIALS_REPLACED not in [event.action for event in recorded.events]


def test_AC_INT_45_manual_test_of_the_old_set_never_confirms_a_reactivation(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    integration, organization = connected_with_x()
    testing, other_admin = admin_of(organization), admin_of(organization)
    old_set = stored_set(integration)
    hold = Hold(monkeypatch, writes, "run_connection_test")
    held = hold.thread = Request(
        testing, lambda: run_manual_connection_test(testing, integration.pk)
    )
    world.script(Operation.TEST_CONNECTION, connected_x())
    held.start()
    try:
        assert hold.reached.wait(PATIENCE)  # J1 answered CONNECTED with X, nothing applied
        disconnect(other_admin, integration)
        world.script(Operation.TEST_CONNECTION, unreachable(ErrorReason.TIMEOUT))
        reactivate(other_admin, integration, J3)
        reactivated, events = stored(integration), len(recorded.events)
    finally:
        hold.release.set()
        held.join(PATIENCE)

    after, new_set = stored(integration), stored_set(integration)
    assert (after.connection_status, after.account_unconfirmed) == ("connection_error", True)
    assert_conflict(held.error)
    assert (after.connection_checked_at, after.updated_at) == (
        reactivated.connection_checked_at,
        reactivated.updated_at,
    )
    assert (old_set.version, new_set.version) == (1, 1)
    assert new_set.pk != old_set.pk
    assert len(recorded.events) == events
