"""``FakeAdapter``: refunds and their reflection in the charge (SPEC-03 design §3.9)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from time import sleep
from typing import Any

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import ErrorReason, Operation, ProviderStatus, RefundStatus
from apps.integrations.providers.fake import world as world_module
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import ChargeOutcome, world
from tests.integrations.engine.fake.helpers import OTHER_KEY, charge_in, fake, timeout
from tests.integrations.engine.stubs import KEY, make_request

REFUND = Operation.REFUND
ALL, PART, REST = Decimal("1500.00"), Decimal("500.25"), Decimal("999.75")


def made() -> list[bool]:
    """Of each ``refund`` the provider received, whether it made one."""
    return [record.created for record in world.operations if record.operation is REFUND]


def test_AC_ENG_20_refund_none_fails_without_calls() -> None:
    assert engine.Capability.REFUND in FakeAdapter.capabilities
    ref = charge_in("paid").provider_ref
    nothing: Any = None
    with pytest.raises(engine.ContractValueError):
        fake().refund(ref, nothing, KEY)
    assert made() == []


def test_AC_ENG_20_refund_reflected_in_get_charge() -> None:
    charge = charge_in("paid")
    ref = charge.provider_ref
    assert (charge.amount, charge.refunds) == (ALL, ())
    first = fake().refund(ref, PART, KEY)
    assert (first.amount, first.status) == (PART, RefundStatus.SUCCEEDED)
    partial = fake().get_charge(ref)
    assert (partial.status, partial.refunds) == (ProviderStatus.PARTIALLY_REFUNDED, (first,))
    second = fake().refund(ref, REST, OTHER_KEY)
    whole = fake().get_charge(ref)
    assert (whole.status, whole.refunds) == (ProviderStatus.REFUNDED, (first, second))
    assert whole.amount == ALL  # what was paid doesn't change
    record = world.operations[1]
    assert (record.operation, record.idempotency_value) == (REFUND, KEY)
    assert (record.provider_ref, record.created) == (ref, True)


@pytest.mark.parametrize(
    ("reported", "status", "left"),
    [
        ("pending", RefundStatus.PENDING, REST),
        ("in_review", RefundStatus.UNKNOWN, REST),
        ("failed", RefundStatus.FAILED, ALL),
    ],
)
def test_AC_ENG_20_refund_not_done_yet_keeps_the_charge_paid(
    reported: str, status: RefundStatus, left: Decimal
) -> None:
    """Only a failed one gives its money back to refund."""
    ref = charge_in("paid").provider_ref
    world.script(REFUND, ChargeOutcome(changes={"state": reported}))
    refund = fake().refund(ref, PART, KEY)
    assert refund.status is status
    charge = fake().get_charge(ref)
    assert (charge.status, charge.refunds) == (ProviderStatus.PAID, (refund,))
    with pytest.raises(engine.ProviderRejected):
        fake().refund(ref, left + Decimal("0.01"), OTHER_KEY)
    assert fake().refund(ref, left, OTHER_KEY).amount == left
    all_done = status is RefundStatus.FAILED  # the second one was for everything
    expected = ProviderStatus.REFUNDED if all_done else ProviderStatus.PARTIALLY_REFUNDED
    assert fake().get_charge(ref).status is expected


def test_AC_ENG_20_refund_over_refundable_is_rejected() -> None:
    ref = charge_in("paid").provider_ref
    with pytest.raises(engine.ProviderRejected) as caught:
        fake().refund(ref, ALL + Decimal("0.01"), KEY)
    assert caught.value.reason is ErrorReason.PROVIDER_REJECTED
    fake().refund(ref, PART, KEY)  # the rejected one didn't use the key
    with pytest.raises(engine.ProviderRejected):
        fake().refund(ref, REST + Decimal("0.01"), OTHER_KEY)
    assert made() == [False, True, False]
    assert len(fake().get_charge(ref).refunds) == 1


@pytest.mark.parametrize(
    "state", ["pending", "canceled", "expired", "failed", "refunded", "in_review"]
)
def test_RN_ENG_16_only_a_paid_charge_is_refunded(state: str) -> None:
    charge = charge_in(state)
    with pytest.raises(engine.ProviderRejected):
        fake().refund(charge.provider_ref, PART, KEY)
    assert fake().get_charge(charge.provider_ref) == charge


def test_RN_ENG_06_same_key_refunds_once() -> None:
    ref = charge_in("paid").provider_ref  # created with the same key: each operation has its own
    refund = fake().refund(ref, PART, KEY)
    assert fake().refund(ref, PART, KEY) == refund
    other = charge_in("paid", idempotency_key=OTHER_KEY).provider_ref
    for charge, amount in ((ref, REST), (other, PART)):
        with capture_logs() as logs, pytest.raises(engine.ProviderValidationError) as caught:
            fake().refund(charge, amount, KEY)
        assert caught.value.reason is ErrorReason.IDEMPOTENCY_CONFLICT
        assert [log["reason"] for log in logs if log.get("alert")] == ["idempotency_conflict"]
    assert made() == [True, False, False, False]
    whole = fake().refund(other, ALL, OTHER_KEY)  # each charge has its own balance and refunds
    assert fake().get_charge(ref).refunds == (refund,)
    assert fake().get_charge(other).refunds == (whole,)


def test_RN_ENG_16_refunds_at_once_never_exceed_the_charge(monkeypatch: pytest.MonkeyPatch) -> None:
    ref, start = charge_in("paid").provider_ref, Barrier(2)
    new_refund = world_module._new_refund

    def slowly(amount: Decimal) -> world_module.Body:
        sleep(0.1)  # enough for the other thread to look at the balance too
        return new_refund(amount)

    def refund(key: str) -> bool:
        start.wait(timeout=5)
        try:
            fake().refund(ref, ALL, key)
        except engine.ProviderRejected:
            return False
        return True

    monkeypatch.setattr(world_module, "_new_refund", slowly)
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(refund, [KEY, OTHER_KEY])) == [False, True]
    assert len(fake().get_charge(ref).refunds) == 1


@pytest.mark.parametrize("was_refunded", [True, False])
def test_RN_ENG_11_refund_after_ambiguous_timeout(was_refunded: bool) -> None:
    ref = charge_in("paid").provider_ref
    world.script(REFUND, ChargeOutcome(lost=timeout()) if was_refunded else timeout())
    with pytest.raises(engine.ProviderUnknown):
        fake().refund(ref, ALL, KEY)
    seen = fake().get_charge(ref).refunds
    assert len(seen) == was_refunded
    refund = fake().refund(ref, ALL, KEY)  # nothing left, but it is the same refund
    assert seen in ((), (refund,))
    assert fake().get_charge(ref).refunds == (refund,)


def test_RN_ENG_16_reported_refund_differs_from_requested() -> None:
    """The core compares it (Q-331): the fake reports, and keeps, what was really refunded."""
    ref = charge_in("paid").provider_ref
    world.script(REFUND, ChargeOutcome(changes={"total": "400.5"}))
    refund = fake().refund(ref, ALL, KEY)
    assert str(refund.amount) == "400.50"
    charge = fake().get_charge(ref)
    assert (charge.status, charge.refunds) == (ProviderStatus.PARTIALLY_REFUNDED, (refund,))


@pytest.mark.parametrize("total", ["10.001", "0.00", "-5.00", "a lot", "NaN"])
def test_RN_ENG_05_invalid_reported_refund_is_invalid_provider_response(total: str) -> None:
    ref = charge_in("paid").provider_ref
    world.script(REFUND, ChargeOutcome(changes={"total": total}))
    for call in (lambda: fake().refund(ref, PART, KEY), lambda: fake().get_charge(ref)):
        with pytest.raises(engine.ProviderUnknown) as caught:
            call()
        assert caught.value.reason is ErrorReason.INVALID_PROVIDER_RESPONSE
    with pytest.raises(engine.ProviderRejected):  # it didn't add money to refund
        fake().refund(ref, ALL + Decimal("0.01"), OTHER_KEY)


def test_RF_ENG_05_refund_of_another_account_is_not_found() -> None:
    charge = charge_in("paid")
    other = fake(token="fake-valid-2")  # noqa: S106
    with pytest.raises(engine.ProviderNotFound):
        other.refund(charge.provider_ref, PART, KEY)
    assert other.create_charge(make_request()).refunds == ()
    assert fake().get_charge(charge.provider_ref) == charge
