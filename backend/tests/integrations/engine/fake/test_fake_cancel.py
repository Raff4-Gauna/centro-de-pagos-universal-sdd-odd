"""``FakeAdapter``: cancel charges (SPEC-03 design §3.9). No DB, no network."""

from __future__ import annotations

from dataclasses import replace

import pytest

from apps.integrations import engine
from apps.integrations.engine import ErrorReason, Operation, ProviderStatus
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import ChargeOutcome, world
from tests.integrations.engine.fake.helpers import OTHER_KEY, charge_in, fake, timeout
from tests.integrations.engine.stubs import KEY, make_request

CANCEL = Operation.CANCEL_CHARGE


def test_RF_ENG_05_cancel_pending_charge_is_kept() -> None:
    assert engine.Capability.CANCEL_CHARGE in FakeAdapter.capabilities
    charge = fake().create_charge(make_request())
    # The key of the creation is free here: each operation has its own.
    canceled = fake().cancel_charge(charge.provider_ref, KEY)
    assert canceled == replace(charge, status=ProviderStatus.CANCELED)
    assert fake().get_charge(charge.provider_ref) == canceled
    assert fake().create_charge(make_request()) == canceled  # a repeated creation: as it is now
    record = world.operations[1]
    assert (record.operation, record.idempotency_value) == (CANCEL, KEY)
    assert (record.provider_ref, record.created) == (charge.provider_ref, False)


@pytest.mark.parametrize("state", ["canceled", "expired", "failed"])
def test_AC_ENG_24_cancel_closed_charge_returns_current(state: str) -> None:
    charge = charge_in(state)
    assert charge.status == state
    assert fake().cancel_charge(charge.provider_ref, KEY) == charge
    assert fake().cancel_charge(charge.provider_ref, OTHER_KEY) == charge


@pytest.mark.parametrize("state", ["paid", "refunded", "partially_refunded"])
def test_AC_ENG_24_cancel_paid_or_refunded_is_not_cancelable(state: str) -> None:
    charge = charge_in(state)
    with pytest.raises(engine.ProviderRejected) as caught:
        fake().cancel_charge(charge.provider_ref, KEY)
    assert caught.value.reason is ErrorReason.CHARGE_NOT_CANCELABLE
    assert fake().get_charge(charge.provider_ref) == charge


def test_AC_ENG_24_cancel_unknown_raises_provider_unknown() -> None:
    charge = charge_in("in_review")
    with pytest.raises(engine.ProviderUnknown) as caught:
        fake().cancel_charge(charge.provider_ref, KEY)
    assert caught.value.reason is ErrorReason.PROVIDER_UNKNOWN
    assert fake().get_charge(charge.provider_ref) == charge


@pytest.mark.parametrize("was_canceled", [True, False])
def test_RN_ENG_11_cancel_after_ambiguous_timeout(was_canceled: bool) -> None:
    ref = fake().create_charge(make_request()).provider_ref
    world.script(CANCEL, ChargeOutcome(lost=timeout()) if was_canceled else timeout())
    with pytest.raises(engine.ProviderUnknown):
        fake().cancel_charge(ref, KEY)
    expected = ProviderStatus.CANCELED if was_canceled else ProviderStatus.PENDING
    assert fake().get_charge(ref).status is expected
    assert fake().cancel_charge(ref, KEY).status is ProviderStatus.CANCELED


def test_RN_ENG_06_cancel_key_belongs_to_one_charge() -> None:
    first = fake().create_charge(make_request())
    second = fake().create_charge(make_request(idempotency_key=OTHER_KEY))
    fake().cancel_charge(second.provider_ref, KEY)
    with pytest.raises(engine.ProviderValidationError) as caught:
        fake().cancel_charge(first.provider_ref, KEY)
    assert caught.value.reason is ErrorReason.IDEMPOTENCY_CONFLICT
    assert fake().get_charge(first.provider_ref) == first
    assert fake().get_charge(second.provider_ref).status is ProviderStatus.CANCELED


def test_RF_ENG_05_cancel_charge_of_another_account_is_not_found() -> None:
    charge = fake().create_charge(make_request())
    with pytest.raises(engine.ProviderNotFound):
        fake(token="fake-valid-2").cancel_charge(charge.provider_ref, KEY)  # noqa: S106
    assert fake().get_charge(charge.provider_ref) == charge
