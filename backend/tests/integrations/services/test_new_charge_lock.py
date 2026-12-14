"""``selectors/locks.py::lock_integration_for_new_charge`` (RN-INT-24, RN-INT-26; T-INT-35).

The lock a new charge takes inside its transaction (design.md §4.5): ``FOR KEY SHARE`` on the
integration, then "usable" and the id and version of the credential set in one read. The races run
with threads, each with its own connection and transaction, as two requests have;
``transaction=True`` because the rows have to be committed for the other connections to see them.
The order is forced: the first one is held inside its transaction until the other one waits on the
lock.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import structlog
from django.db import connection, transaction
from django.db.transaction import TransactionManagementError
from django.test.utils import CaptureQueriesContext
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import NotFound

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.querysets import TenantScopeError
from apps.integrations.engine import Capability
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.selectors.integrations import lock_integration
from apps.integrations.selectors.locks import NewChargeLock, lock_integration_for_new_charge
from apps.integrations.selectors.usability import (
    IntegrationNotUsable,
    IntegrationNotUsableReason,
)
from apps.integrations.services.integration_lifecycle import (
    PendingCharges,
    disconnect_integration,
)
from tests.fakes.engine import registry_override
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_replace_concurrency import (
    PATIENCE,
    wait_for_a_blocked_backend,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

THIS_MODULE = "tests.integrations.services.test_new_charge_lock"


class ChargesPort:
    """A charges module: what its port answers, and a hold while the disconnection asks it."""

    pending = threading.Event()
    asked = threading.Event()
    answer = threading.Event()

    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> bool:
        self.asked.set()
        assert self.answer.wait(PATIENCE)
        return self.pending.is_set()


class NoChargeCapabilityFake(FakeAdapter):
    capabilities = frozenset({Capability.PAYMENT_STATUS, Capability.POS_MANAGEMENT})


@pytest.fixture(autouse=True)
def fake_enabled(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    settings.INTEGRATIONS_PENDING_CHARGES_PORT = f"{THIS_MODULE}.ChargesPort"
    for event in (ChargesPort.pending, ChargesPort.asked, ChargesPort.answer):
        event.clear()
    with registry_override(FakeAdapter):
        yield


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


class InThread(threading.Thread):
    """``work(ctx, integration_id)`` in its own thread, connection and tenant scope."""

    def __init__(
        self, work: Callable[[TenantContext, uuid.UUID], object], ctx: TenantContext, pk: uuid.UUID
    ) -> None:
        super().__init__(daemon=True)
        self.work, self.ctx, self.pk = work, ctx, pk
        self.result: object = None
        self.error: BaseException | None = None

    def run(self) -> None:
        try:
            with tenant_scope(self.ctx):
                self.result = self.work(self.ctx, self.pk)
        except BaseException as error:  # handed to the test, which asserts on it
            self.error = error
        finally:
            connection.close()


def new_charge(ctx: TenantContext, integration_id: uuid.UUID) -> NewChargeLock:
    """The transaction of SPEC-06: the lock, and only then the ``pending`` charge."""
    with transaction.atomic():
        lock = lock_integration_for_new_charge(ctx, integration_id)
        ChargesPort.pending.set()
        return lock


def usable_integration(name: str = "A") -> Integration:
    return new_integration(new_org(name), account_id="fake-acct-x", connection_status="connected")


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def sets_of(integration: Integration) -> Any:
    return CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk)


# --- RN-INT-24: disconnecting and a new charge never interleave ---


def test_RN_INT_24_disconnect_vs_new_charge_lock() -> None:
    """The charge locks first: the disconnection waits, sees its ``pending`` and is refused."""
    integration = usable_integration()
    ctx, admin = system_ctx(integration.organization_id), admin_of(integration.organization)
    locked, release = threading.Event(), threading.Event()
    ChargesPort.answer.set()

    def slow_charge(ctx: TenantContext, integration_id: uuid.UUID) -> NewChargeLock:
        with transaction.atomic():
            lock = lock_integration_for_new_charge(ctx, integration_id)
            locked.set()
            assert release.wait(PATIENCE)
            ChargesPort.pending.set()  # inserted at the very end: whoever did not wait misses it
            return lock

    charge = InThread(slow_charge, ctx, integration.pk)
    disconnection = InThread(disconnect_integration, admin, integration.pk)
    charge.start()
    try:
        assert locked.wait(PATIENCE)
        disconnection.start()
        assert wait_for_a_blocked_backend()
        assert not ChargesPort.asked.is_set()  # it waits before looking for pending charges
    finally:
        release.set()
        charge.join(PATIENCE)
        disconnection.join(PATIENCE)

    assert charge.error is None
    assert charge.result == NewChargeLock(
        integration_id=integration.pk,
        credential_set_id=sets_of(integration).get().pk,
        credential_version=1,
    )
    assert isinstance(disconnection.error, PendingCharges)
    assert stored(integration).status == "active"
    assert sets_of(integration).exists()


def test_RN_INT_24_new_charge_after_disconnect_is_refused() -> None:
    """The disconnection locks first: the charge waits, reads ``disconnected``, is not created."""
    integration = usable_integration()
    ctx, admin = system_ctx(integration.organization_id), admin_of(integration.organization)
    disconnection = InThread(disconnect_integration, admin, integration.pk)
    charge = InThread(new_charge, ctx, integration.pk)
    disconnection.start()
    try:
        assert ChargesPort.asked.wait(PATIENCE)  # it holds the row FOR UPDATE
        charge.start()
        assert wait_for_a_blocked_backend()
    finally:
        ChargesPort.answer.set()
        disconnection.join(PATIENCE)
        charge.join(PATIENCE)

    assert disconnection.error is None
    assert isinstance(charge.error, IntegrationNotUsable)
    assert charge.error.reason is IntegrationNotUsableReason.INACTIVE
    assert not ChargesPort.pending.is_set()
    assert stored(integration).status == "disconnected"


def test_RN_INT_24_charges_and_status_changes_do_not_wait_for_each_other() -> None:
    """``KEY SHARE`` is compatible with itself and with ``NO KEY UPDATE`` (design.md §4.5)."""
    integration = usable_integration()
    ctx = system_ctx(integration.organization_id)

    def status_change(ctx: TenantContext, integration_id: uuid.UUID) -> None:
        with transaction.atomic():
            lock_integration(ctx, integration_id).save(update_fields=["updated_at"])

    with tenant_scope(ctx), transaction.atomic():
        lock_integration_for_new_charge(ctx, integration.pk)
        others = [InThread(work, ctx, integration.pk) for work in (new_charge, status_change)]
        for other in others:
            other.start()
        for other in others:
            other.join(PATIENCE)  # finished while this transaction still holds its lock
        assert [(other.is_alive(), other.error) for other in others] == [(False, None)] * 2


# --- What it locks and what it returns ---


def test_RN_INT_26_lock_is_key_share_and_one_read_gives_version_and_state() -> None:
    integration = usable_integration()
    sets_of(integration).update(version=7)
    ctx = system_ctx(integration.organization_id)

    with (
        tenant_scope(ctx),
        transaction.atomic(),
        CaptureQueriesContext(connection) as captured,
    ):
        lock = lock_integration_for_new_charge(ctx, integration.pk)

    assert lock == NewChargeLock(
        integration_id=integration.pk,
        credential_set_id=sets_of(integration).get().pk,
        credential_version=7,
    )
    about_rows = [q["sql"] for q in captured.captured_queries if "FROM" in q["sql"]]
    [locking, reading] = about_rows
    assert locking.endswith("FOR KEY SHARE")
    assert "WHERE organization_id = " in locking
    # A replacement may commit between two reads: state and version come in the same one.
    assert "account_unconfirmed" in reading
    assert "integrations_credentialset" in reading
    assert "ciphertext" not in reading


def test_RN_INT_26_lock_without_charge_capability_or_set_is_refused() -> None:
    integration = usable_integration()
    ctx = system_ctx(integration.organization_id)

    with registry_override(NoChargeCapabilityFake), tenant_scope(ctx):
        with pytest.raises(IntegrationNotUsable) as refused:
            new_charge(ctx, integration.pk)
        assert refused.value.reason is IntegrationNotUsableReason.CAPABILITY_NOT_SUPPORTED

    sets_of(integration).delete()  # no service leaves it active without a set: fails closed
    with tenant_scope(ctx), pytest.raises(IntegrationNotUsable) as refused:
        new_charge(ctx, integration.pk)
    assert refused.value.reason is IntegrationNotUsableReason.INACTIVE


def test_RN_INT_26_lock_of_other_org_not_found() -> None:
    of_b = usable_integration("B")
    ctx = system_ctx(new_org("A").id)

    with tenant_scope(ctx):
        with pytest.raises(NotFound) as other, CaptureQueriesContext(connection) as refused:
            new_charge(ctx, of_b.pk)
        with pytest.raises(NotFound) as missing:
            new_charge(ctx, uuid.uuid4())
        # Nor with the context of another organization than the active one: nothing is locked.
        with (
            CaptureQueriesContext(connection) as captured,
            transaction.atomic(),
            pytest.raises(TenantScopeError),
        ):
            lock_integration_for_new_charge(system_ctx(of_b.organization_id), of_b.pk)
    assert other.value.detail == missing.value.detail
    # A lock that took no row ends there: nothing is read without it.
    [locking] = [q["sql"] for q in refused.captured_queries if "FROM" in q["sql"]]
    assert locking.endswith("FOR KEY SHARE")
    assert not [q for q in captured.captured_queries if "FOR KEY SHARE" in q["sql"]]


def test_RN_INT_24_lock_outside_a_transaction_raises() -> None:
    integration = usable_integration()
    ctx = system_ctx(integration.organization_id)

    with tenant_scope(ctx), pytest.raises(TransactionManagementError):
        lock_integration_for_new_charge(ctx, integration.pk)
