"""A new charge is tied to its credential set, and rejected credentials admit none (T-INT-53).

``provider_session`` compares the id and the version of the set with those of the ``NewChargeLock``
(Q-439 a), design.md §4.7): a disconnection and a reactivation store another row, at version 1
again, so the version alone would let a charge admitted with J1 leave with J2 (AC-INT-45). With the
same set, an integration the provider refused since the lock (``credentials_invalid``, Q-440 a))
admits no new charge, while the operations on existing charges go on (AC-INT-18, RN-INT-15). The
race runs with threads and committed rows, its order forced by events. Values are synthetic.
"""

from __future__ import annotations

import threading
import uuid
from typing import Any

import pytest
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import ChargeResult, ErrorReason, Operation
from apps.integrations.models import Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.selectors.locks import NewChargeLock
from apps.integrations.selectors.usability import IntegrationNotUsable, IntegrationNotUsableReason
from apps.integrations.services.integration_lifecycle import (
    disconnect_integration,
    reactivate_with_credentials,
)
from apps.integrations.services.provider_gateway import provider_session
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.engine.stubs import make_request
from tests.integrations.services.test_manual_connection_test import (
    admin_of,
    connected,
    unreachable,
)
from tests.integrations.services.test_new_charge_lock import InThread
from tests.integrations.services.test_replace_concurrency import PATIENCE
from tests.integrations.services.test_resolve_context import secrets_of
from tests.integrations.services.test_session_new_charge import (
    J2,
    NAME,
    UNCONFIRMED,
    X,
    calls,
    create_charge,
    decrypted,
    fake_enabled,
    locked,
    no_cached_loggers,
    reason_of,
    sets_of,
    take_lock,
    update,
    usable_integration,
)
from tests.tenancy.locking import PLATFORM, system_ctx

pytestmark = pytest.mark.django_db

__all__ = ["decrypted", "fake_enabled", "no_cached_loggers"]

_R = IntegrationNotUsableReason
REFUSED: dict[str, Any] = {
    "connection_status": "credentials_invalid",
    "connection_reason": "provider_auth_error",
}


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("outcome", "unconfirmed"),
    [(connected(X), False), (unreachable(ErrorReason.TIMEOUT), True)],
    ids=["connected_same_account", "unreachable"],
)
def test_AC_INT_45_reactivation_between_lock_and_call_fails_without_calls(
    outcome: Any, unconfirmed: bool, decrypted: list[uuid.UUID]
) -> None:
    """The charge commits with J1; J1 is deleted and J2 stored at the same version: refused.

    Confirmed on the same account, the integration is usable again: only the id tells J2 from J1.
    """
    integration = usable_integration()
    j1 = sets_of(integration).get()
    ctx, admin = system_ctx(integration.organization_id), admin_of(integration.organization)
    pending, reactivated = threading.Event(), threading.Event()
    locks: list[NewChargeLock] = []

    def new_charge(ctx: TenantContext, integration_id: uuid.UUID) -> ChargeResult:
        locks.append(take_lock(ctx, integration_id))
        pending.set()
        assert reactivated.wait(PATIENCE)
        return create_charge(ctx, integration_id, locks[0])

    def reactivation(ctx: TenantContext, integration_id: uuid.UUID) -> None:
        # No charges module yet: its port sees no pending charge to refuse this (RN-INT-24).
        disconnect_integration(ctx, integration_id)
        reactivate_with_credentials(ctx, integration_id, credentials=J2)

    world.script(Operation.TEST_CONNECTION, outcome)
    charging = InThread(new_charge, ctx, integration.pk)
    reactivating = InThread(reactivation, admin, integration.pk)
    charging.start()
    try:
        assert pending.wait(PATIENCE)
        reactivating.start()
        reactivating.join(PATIENCE)
        assert not reactivating.is_alive()
        assert reactivating.error is None
    finally:
        reactivated.set()
        charging.join(PATIENCE)

    assert not charging.is_alive()
    j2 = sets_of(integration).get()
    assert j2.pk != j1.pk
    assert (j1.version, j2.version) == (1, 1)
    after = Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)
    assert (after.status, after.account_unconfirmed) == ("active", unconfirmed)
    assert locks == [
        NewChargeLock(integration_id=integration.pk, credential_set_id=j1.pk, credential_version=1)
    ]
    assert isinstance(charging.error, IntegrationNotUsable)
    assert charging.error.reason is _R.CREDENTIALS_CHANGED
    assert calls() == [Operation.TEST_CONNECTION]  # the reactivation's, nothing of the charge
    assert decrypted == []


def test_AC_INT_18_credentials_invalid_still_resolves_for_existing_charge(
    decrypted: list[uuid.UUID],
) -> None:
    """Refused after the lock: no new charge with that same set, and an existing one is read."""
    integration = usable_integration()
    ctx, lock = system_ctx(integration.organization_id), locked(integration)
    ref = fake(token=secrets_of(NAME)["api_token"]).create_charge(make_request()).provider_ref
    world.operations.clear()
    update(integration, **REFUSED)

    assert reason_of(integration, lock) is _R.CREDENTIALS_INVALID
    assert (decrypted, calls()) == ([], [])

    with (
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        assert adapter.get_charge(ref).provider_ref == ref
    assert decrypted == [integration.pk]
    assert calls() == [Operation.GET_CHARGE]


def test_RN_INT_26_credentials_changed_wins_over_credentials_invalid() -> None:
    """The one reason SPEC-06 retries: the refused set may be another than the lock's."""
    integration = usable_integration()
    lock = locked(integration)
    sets_of(integration).update(version=2)
    update(integration, **REFUSED)

    assert reason_of(integration, lock) is _R.CREDENTIALS_CHANGED


def test_RN_INT_26_credentials_invalid_goes_after_the_account_and_before_the_provider(
    settings: SettingsWrapper,
) -> None:
    """The order of design.md §4.5: the first condition that fails gives the reason."""
    integration = usable_integration()
    lock = locked(integration)
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): False}

    update(integration, **REFUSED)
    assert reason_of(integration, lock) is _R.CREDENTIALS_INVALID
    update(integration, **{**UNCONFIRMED, **REFUSED})
    assert reason_of(integration, lock) is _R.ACCOUNT_UNCONFIRMED
