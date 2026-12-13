"""``provider_session`` of a new charge, with its ``NewChargeLock`` (T-INT-36; design.md §4.7).

Between the transaction that commits the ``pending`` charge and the call to the provider, another
set of credentials may be stored or the integration may stop being usable (design.md §4.5). The
session of ``create_charge`` then raises ``IntegrationNotUsable(reason)``: nothing is decrypted and
the provider gets no call (AC-INT-45, RN-INT-26, Q-430 a)). The operations on existing charges
never look at any of it (RN-INT-15). The race runs with threads and committed rows, its order
forced by events. Values are synthetic.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterator
from dataclasses import replace
from typing import Any

import pytest
import structlog
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import NotFound

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import (
    Capability,
    ChargeResult,
    ErrorReason,
    Operation,
    ProviderAuthError,
    ProviderRef,
)
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.selectors.locks import NewChargeLock, lock_integration_for_new_charge
from apps.integrations.selectors.usability import (
    IntegrationNotUsable,
    IntegrationNotUsableReason,
)
from apps.integrations.services import resolve_context
from apps.integrations.services.provider_gateway import provider_session
from apps.integrations.services.replace_credentials import replace_credentials
from tests.fakes.engine import registry_override
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.engine.stubs import make_request
from tests.integrations.services.test_manual_connection_test import (
    admin_of,
    connected,
    unreachable,
)
from tests.integrations.services.test_new_charge_lock import InThread
from tests.integrations.services.test_replace_concurrency import PATIENCE
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

_R = IntegrationNotUsableReason
NAME, X = "Cuenta 1", "fake-acct-equis"
J2 = {"api_token": "fake-juego-dos", "webhook_secret": "fake-avisos-dos"}
UNCONFIRMED: dict[str, Any] = {
    "account_unconfirmed": True,
    "connection_status": "connection_error",
    "connection_reason": "timeout",
}


class NoChargeCapabilityFake(FakeAdapter):
    capabilities = frozenset({Capability.PAYMENT_STATUS, Capability.POS_MANAGEMENT})


@pytest.fixture(autouse=True)
def fake_enabled(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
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


@pytest.fixture(autouse=True)
def decrypted(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    """The integrations whose set the resolution decrypted."""
    opened: list[uuid.UUID] = []
    real: Callable[..., dict[str, str]] = resolve_context.open_sealed

    def spy(keyring: Any, organization_id: uuid.UUID, pk: uuid.UUID, sealed: Any) -> dict[str, str]:
        opened.append(pk)
        return real(keyring, organization_id, pk, sealed)

    monkeypatch.setattr(resolve_context, "open_sealed", spy)
    return opened


def usable_integration(org: str = "A") -> Integration:
    return new_integration(new_org(org), NAME, account_id=X, connection_status="connected")


def update(integration: Integration, **fields: Any) -> None:
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(**fields)


def sets_of(integration: Integration) -> Any:
    return CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk)


def take_lock(ctx: TenantContext, integration_id: uuid.UUID) -> NewChargeLock:
    """The transaction of SPEC-06 that commits the ``pending`` charge, whole."""
    with transaction.atomic():
        return lock_integration_for_new_charge(ctx, integration_id)


def locked(integration: Integration) -> NewChargeLock:
    ctx = system_ctx(integration.organization_id)
    with tenant_scope(ctx):
        return take_lock(ctx, integration.pk)


def create_charge(
    ctx: TenantContext, integration_id: uuid.UUID, lock: NewChargeLock | None
) -> ChargeResult:
    with provider_session(
        ctx, integration_id, operation=Operation.CREATE_CHARGE, new_charge=lock
    ) as adapter:
        return adapter.create_charge(make_request())


def charge(integration: Integration, lock: NewChargeLock | None) -> ChargeResult:
    ctx = system_ctx(integration.organization_id)
    with tenant_scope(ctx):
        return create_charge(ctx, integration.pk, lock)


def reason_of(integration: Integration, lock: NewChargeLock) -> IntegrationNotUsableReason:
    with pytest.raises(IntegrationNotUsable) as refused:
        charge(integration, lock)
    return refused.value.reason


def calls() -> list[Operation]:
    """What the provider received, in order."""
    return [record.operation for record in world.operations]


# --- AC-INT-45 ---


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("outcome", "unconfirmed"),
    [(unreachable(ErrorReason.TIMEOUT), True), (connected(X), False)],
    ids=["unreachable", "connected_same_account"],
)
def test_AC_INT_45_replace_between_lock_and_call_fails_without_calls(
    outcome: Any, unconfirmed: bool, decrypted: list[uuid.UUID]
) -> None:
    """The charge commits with J1, J2 is stored, the charge opens its session: refused.

    With J2 confirmed on the same account only its version tells it from J1 (design.md §11.3).
    """
    integration = usable_integration()
    ctx, admin = system_ctx(integration.organization_id), admin_of(integration.organization)
    pending, replaced = threading.Event(), threading.Event()
    locks: list[NewChargeLock] = []

    def new_charge(ctx: TenantContext, integration_id: uuid.UUID) -> ChargeResult:
        locks.append(take_lock(ctx, integration_id))
        pending.set()
        assert replaced.wait(PATIENCE)
        return create_charge(ctx, integration_id, locks[0])

    def replacement(ctx: TenantContext, integration_id: uuid.UUID) -> None:
        replace_credentials(ctx, integration_id, credentials=J2)

    world.script(Operation.TEST_CONNECTION, outcome)
    charging = InThread(new_charge, ctx, integration.pk)
    replacing = InThread(replacement, admin, integration.pk)
    charging.start()
    try:
        assert pending.wait(PATIENCE)
        replacing.start()
        replacing.join(PATIENCE)  # the lock of the charge does not stop it
        assert replacing.error is None
    finally:
        replaced.set()
        charging.join(PATIENCE)

    assert not charging.is_alive()
    assert locks == [NewChargeLock(integration_id=integration.pk, credential_version=1)]
    assert isinstance(charging.error, IntegrationNotUsable)
    assert charging.error.reason is _R.CREDENTIALS_CHANGED
    assert calls() == [Operation.TEST_CONNECTION]  # the replacement's, nothing of the charge
    assert decrypted == []
    assert sets_of(integration).get().version == 2
    after = Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)
    assert after.account_unconfirmed is unconfirmed


def test_AC_INT_45_existing_charge_operation_still_uses_current_set() -> None:
    """In the state that refuses the new charge, a charge that exists is read with J2."""
    integration = usable_integration()
    ctx, admin = system_ctx(integration.organization_id), admin_of(integration.organization)
    lock = locked(integration)
    ref = fake(token=J2["api_token"]).create_charge(make_request()).provider_ref
    world.script(Operation.TEST_CONNECTION, unreachable(ErrorReason.TIMEOUT))
    with tenant_scope(admin):
        replace_credentials(admin, integration.pk, credentials=J2)
    world.operations.clear()
    assert reason_of(integration, lock) is _R.CREDENTIALS_CHANGED

    with (
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        assert adapter.get_charge(ref).provider_ref == ref  # only J2's account has it
    assert calls() == [Operation.GET_CHARGE]


# --- RN-INT-15: an existing charge never looks at "usable" ---


def test_RN_INT_15_existing_charge_operation_ignores_usable(settings: SettingsWrapper) -> None:
    integration = usable_integration()
    ctx = system_ctx(integration.organization_id)
    ref = fake(token=secrets_of(NAME)["api_token"]).create_charge(make_request()).provider_ref
    world.operations.clear()
    update(integration, **UNCONFIRMED, status="inactive", deactivated_at=timezone.now())
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): False}

    with (
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.CANCEL_CHARGE) as adapter,
    ):
        adapter.cancel_charge(ref, idempotency_key=str(uuid.UUID(int=1)))
    assert calls() == [Operation.CANCEL_CHARGE]


def test_RN_INT_15_existing_charge_operation_with_lock_is_type_error(
    decrypted: list[uuid.UUID],
) -> None:
    integration = usable_integration()
    ctx, lock = system_ctx(integration.organization_id), locked(integration)

    with (
        tenant_scope(ctx),
        pytest.raises(TypeError, match="does not create a charge"),
        provider_session(
            ctx, integration.pk, operation=Operation.GET_CHARGE, new_charge=lock
        ) as adapter,
    ):
        adapter.get_charge(ProviderRef("fake-chg-desconocido"))
    assert (decrypted, calls()) == ([], [])


# --- RN-INT-26: a new charge, only with its lock and on a usable integration ---


def test_RN_INT_26_create_charge_with_its_lock_is_one_read_and_one_call(
    decrypted: list[uuid.UUID],
) -> None:
    integration = usable_integration()
    lock = locked(integration)

    with CaptureQueriesContext(connection) as captured:
        assert charge(integration, lock).provider_ref
    [reading] = [q["sql"] for q in captured.captured_queries if "FROM" in q["sql"]]
    assert "version" in reading  # the version, the state and the set come together
    assert "account_unconfirmed" in reading
    assert "ciphertext" in reading
    assert decrypted == [integration.pk]
    assert calls() == [Operation.CREATE_CHARGE]


def test_RN_INT_26_create_charge_without_lock_is_type_error(decrypted: list[uuid.UUID]) -> None:
    integration = usable_integration()
    ctx = system_ctx(integration.organization_id)

    with pytest.raises(TypeError, match="NewChargeLock"):
        charge(integration, None)
    with (
        tenant_scope(ctx),
        pytest.raises(TypeError, match="NewChargeLock"),
        provider_session(ctx, integration.pk, operation=Operation.CREATE_CHARGE) as adapter,
    ):
        adapter.create_charge(make_request())
    assert (decrypted, calls()) == ([], [])


def test_RN_INT_26_lock_of_another_integration_is_refused(decrypted: list[uuid.UUID]) -> None:
    """Both sets are version 1 and both integrations usable: only the lock's id tells."""
    integration = usable_integration()
    sibling = new_integration(
        integration.organization,
        "Cuenta 2",
        account_id="fake-acct-2",
        connection_status="connected",
    )

    with pytest.raises(ValueError, match="another integration"):
        charge(integration, locked(sibling))
    assert (decrypted, calls()) == ([], [])


def test_RN_INT_26_version_changed_reason_credentials_changed(decrypted: list[uuid.UUID]) -> None:
    integration = usable_integration()
    lock = locked(integration)

    sets_of(integration).update(version=2)  # everything else still usable
    assert reason_of(integration, lock) is _R.CREDENTIALS_CHANGED
    # The version is checked first (design.md §4.7): it wins over the rest.
    update(integration, **UNCONFIRMED)
    assert reason_of(integration, lock) is _R.CREDENTIALS_CHANGED
    # Any other version, not only a newer one.
    assert reason_of(integration, replace(lock, credential_version=3)) is _R.CREDENTIALS_CHANGED
    assert (decrypted, calls()) == ([], [])


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"status": "inactive", "deactivated_at": timezone.now()}, _R.INACTIVE),
        ({"account_id": None}, _R.UNKNOWN_ACCOUNT),
        (UNCONFIRMED, _R.ACCOUNT_UNCONFIRMED),
    ],
)
def test_RN_INT_26_no_longer_usable_with_the_same_set_is_refused(
    fields: dict[str, Any], reason: IntegrationNotUsableReason, decrypted: list[uuid.UUID]
) -> None:
    integration = usable_integration()
    lock = locked(integration)
    update(integration, **{"connection_status": "unverified", **fields})

    assert reason_of(integration, lock) is reason
    assert (decrypted, calls()) == ([], [])


def test_RN_INT_26_provider_or_capability_gone_is_refused(
    settings: SettingsWrapper, decrypted: list[uuid.UUID]
) -> None:
    integration = usable_integration()
    lock = locked(integration)

    with registry_override(NoChargeCapabilityFake):
        assert reason_of(integration, lock) is _R.CAPABILITY_NOT_SUPPORTED
    with registry_override():
        assert reason_of(integration, lock) is _R.PROVIDER_UNAVAILABLE
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): False}
    assert reason_of(integration, lock) is _R.PROVIDER_UNAVAILABLE
    assert (decrypted, calls()) == ([], [])


def test_RN_INT_26_disconnected_after_the_lock_is_inactive() -> None:
    """There is no set to compare the version of: the state gives the reason."""
    integration = usable_integration()
    lock = locked(integration)
    now = timezone.now()

    sets_of(integration).delete()  # no service leaves it active without a set: fails closed
    assert reason_of(integration, lock) is _R.INACTIVE
    gone = {"deactivated_at": now, "disconnected_at": now}
    update(integration, status="disconnected", connection_status="unverified", **gone)
    assert reason_of(integration, lock) is _R.INACTIVE
    assert calls() == []


def test_RN_INT_26_create_charge_of_other_org_not_found() -> None:
    of_b = usable_integration("B")
    lock, ctx = locked(of_b), system_ctx(new_org("A").id)

    with tenant_scope(ctx), pytest.raises(NotFound):
        create_charge(ctx, of_b.pk, lock)
    assert calls() == []


def test_RN_INT_21_auth_error_of_a_new_charge_marks_invalid() -> None:
    """The report still carries the version of the one read (design.md §4.7)."""
    integration = usable_integration()
    lock = locked(integration)
    world.script(Operation.CREATE_CHARGE, ProviderAuthError(provider_code="fake"))

    with pytest.raises(ProviderAuthError):
        charge(integration, lock)
    after = Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)
    assert after.connection_status == "credentials_invalid"
    assert calls() == [Operation.CREATE_CHARGE]
