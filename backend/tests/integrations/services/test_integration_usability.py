"""``selectors/usability.py::get_usable_integration`` (RF-INT-11, RN-INT-14, RN-INT-26; T-INT-35).

What SPEC-06 asks before a new charge: an integration is usable when it is active, its account is
known and confirmed, its credentials are not ones the provider refused (Q-440 a)), its provider is
available (registered and with its flag on, Q-422 a)) and it declares the capability. Each condition
that fails has its reason; an integration of another organization is the ``404`` of one that does
not exist (RN-INT-09). AC-INT-36 and AC-INT-45 walk the whole way through the real services.
On the real database; values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.db import transaction
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import NotFound

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import Capability, ErrorReason, Operation, ProviderUnknown
from apps.integrations.errors import AccountAlreadyConnected, AccountMismatch
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.selectors.locks import lock_integration_for_new_charge
from apps.integrations.selectors.usability import (
    IntegrationNotUsable,
    IntegrationNotUsableReason,
    UsableIntegration,
    get_usable_integration,
)
from apps.integrations.services.replace_credentials import replace_credentials
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_manual_connection_test import (
    admin_of,
    connected,
    run,
    unreachable,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

_R = IntegrationNotUsableReason
QR, POS = Capability.QR_PAYMENT, Capability.POS_PAYMENT
NAME, X, Y = "Cuenta 1", "fake-acct-equis", "fake-acct-ye"
CONNECTION = Operation.TEST_CONNECTION
CONNECTED: dict[str, Any] = {"account_id": X, "connection_status": "connected"}
J2 = {"api_token": "fake-juego-dos", "webhook_secret": "fake-avisos-dos"}


class OnlyPosFake(FakeAdapter):
    """The fake without QR payments."""

    capabilities = frozenset({POS, Capability.PAYMENT_STATUS, Capability.POS_MANAGEMENT})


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


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def usable(
    integration: Integration, capability: Capability = QR, ctx: TenantContext | None = None
) -> UsableIntegration:
    """As SPEC-06 asks it, under the tenant the request runs in."""
    ctx = ctx or system_ctx(integration.organization_id)
    with tenant_scope(ctx):
        return get_usable_integration(ctx, integration.pk, capability)


def reason_of(integration: Integration, capability: Capability = QR) -> str:
    with pytest.raises(IntegrationNotUsable) as refused:
        usable(integration, capability)
    return refused.value.reason


def lock_reason_of(integration: Integration) -> str:
    ctx = system_ctx(integration.organization_id)
    with (
        pytest.raises(IntegrationNotUsable) as refused,
        tenant_scope(ctx),
        transaction.atomic(),
    ):
        lock_integration_for_new_charge(ctx, integration.pk)
    return refused.value.reason


def update(integration: Integration, **fields: Any) -> None:
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(**fields)


def test_RN_INT_26_active_confirmed_integration_is_usable(org_a: Organization) -> None:
    integration = new_integration(org_a, NAME, **CONNECTED)

    assert usable(integration) == UsableIntegration(
        integration_id=integration.pk, provider_code="fake", environment="test"
    )


def test_AC_INT_18_inactive_integration_not_usable(org_a: Organization) -> None:
    integration = new_integration(org_a, NAME, **CONNECTED)
    now = timezone.now()

    update(integration, status="inactive", deactivated_at=now)
    assert reason_of(integration) == _R.INACTIVE

    update(integration, status="disconnected", connection_status="unverified", disconnected_at=now)
    assert reason_of(integration) == _R.INACTIVE


def test_AC_INT_36_unknown_account_not_usable(org_a: Organization) -> None:
    saved_unreachable: dict[str, Any] = {
        "connection_status": "connection_error",
        "connection_reason": "timeout",
    }
    free = new_integration(org_a, NAME, **saved_unreachable)
    taken = new_integration(org_a, "Cuenta 2", **saved_unreachable)
    new_integration(new_org("B"), "Cuenta B", account_id=Y, connection_status="connected")
    admin = admin_of(org_a)
    assert reason_of(free) == reason_of(taken) == _R.UNKNOWN_ACCOUNT

    world.script(CONNECTION, connected(X))  # nobody has X: the test gives the account
    run(admin, free)
    assert usable(free).integration_id == free.pk

    world.script(CONNECTION, connected(Y))  # Y is of an integration of B
    with pytest.raises(AccountAlreadyConnected):
        run(admin, taken)
    assert reason_of(taken) == _R.UNKNOWN_ACCOUNT


@pytest.mark.parametrize(
    "outcome",
    [unreachable(ErrorReason.TIMEOUT), ProviderUnknown(provider_code="fake")],
    ids=["unreachable", "unknown"],
)
def test_AC_INT_45_unconfirmed_not_usable_and_lock_rejects(
    org_a: Organization, outcome: Any
) -> None:
    integration = new_integration(org_a, NAME, **CONNECTED)
    admin = admin_of(org_a)
    assert usable(integration).integration_id == integration.pk

    world.script(CONNECTION, outcome)
    with tenant_scope(admin):
        replace_credentials(admin, integration.pk, credentials=J2)
    assert reason_of(integration) == lock_reason_of(integration) == _R.ACCOUNT_UNCONFIRMED

    world.script(CONNECTION, connected(Y))  # another account confirms nothing
    with pytest.raises(AccountMismatch):
        run(admin, integration)
    assert reason_of(integration) == lock_reason_of(integration) == _R.ACCOUNT_UNCONFIRMED

    world.script(CONNECTION, connected(X))
    run(admin, integration)
    assert usable(integration).integration_id == integration.pk
    ctx = system_ctx(org_a.id)
    with tenant_scope(ctx), transaction.atomic():
        assert lock_integration_for_new_charge(ctx, integration.pk).credential_version == 2


def test_AC_INT_18_credentials_invalid_not_usable_and_lock_rejects(org_a: Organization) -> None:
    """The provider already refused that set (Q-440 a)): knowing the account is not enough."""
    refused: dict[str, Any] = {
        "connection_status": "credentials_invalid",
        "connection_reason": "provider_auth_error",
    }
    integration = new_integration(org_a, NAME, account_id=X, **refused)
    assert reason_of(integration) == lock_reason_of(integration) == _R.CREDENTIALS_INVALID

    world.script(CONNECTION, connected(X))  # the provider takes them again
    run(admin_of(org_a), integration)
    assert usable(integration).integration_id == integration.pk


def test_AC_INT_18_connection_error_with_confirmed_account_is_usable(org_a: Organization) -> None:
    """It may be transient (Q-440 a)): neither the selector nor the lock asks for ``connected``."""
    failed: dict[str, Any] = {
        "connection_status": "connection_error",
        "connection_reason": "timeout",
    }
    integration = new_integration(org_a, NAME, account_id=X, **failed)

    assert usable(integration).integration_id == integration.pk
    ctx = system_ctx(org_a.id)
    with tenant_scope(ctx), transaction.atomic():
        assert lock_integration_for_new_charge(ctx, integration.pk).integration_id == integration.pk


def test_RN_INT_26_capability_not_declared_not_usable(org_a: Organization) -> None:
    integration = new_integration(org_a, NAME, **CONNECTED)

    with registry_override(OnlyPosFake):
        assert reason_of(integration, QR) == _R.CAPABILITY_NOT_SUPPORTED
        assert usable(integration, POS).integration_id == integration.pk


def test_Q_422_provider_flag_off_not_usable(org_a: Organization, settings: SettingsWrapper) -> None:
    integration = new_integration(org_a, NAME, **CONNECTED)

    with registry_override():  # out of the registry, with its flag on
        assert reason_of(integration) == lock_reason_of(integration) == _R.PROVIDER_UNAVAILABLE

    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): False}
    assert reason_of(integration) == lock_reason_of(integration) == _R.PROVIDER_UNAVAILABLE


def test_RN_INT_26_other_org_not_found(org_a: Organization) -> None:
    of_b = new_integration(new_org("B"), NAME, **CONNECTED)
    ctx = system_ctx(org_a.id)

    with pytest.raises(NotFound) as other:
        usable(of_b, ctx=ctx)
    with tenant_scope(ctx), pytest.raises(NotFound) as missing:
        get_usable_integration(ctx, uuid.uuid4(), QR)
    assert other.value.detail == missing.value.detail
