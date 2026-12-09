"""``FakeAdapter``: invalid data, rejections and foreign exceptions (SPEC-03 design §3.9)."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import ErrorReason, Operation, ProviderRef
from apps.integrations.providers.fake.world import ChargeOutcome, world
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.engine.stubs import KEY, make_request

CREATE, GET, FIND = Operation.CREATE_CHARGE, Operation.GET_CHARGE, Operation.FIND_CHARGE
CANCEL = Operation.CANCEL_CHARGE

CALLS: dict[Operation, Callable[[ProviderRef], engine.ChargeResult | None]] = {
    CREATE: lambda ref: fake().create_charge(make_request()),
    GET: lambda ref: fake().get_charge(ref),
    FIND: lambda ref: fake().find_charge("chg_01"),
    CANCEL: lambda ref: fake().cancel_charge(ref, KEY),
}


def existing(operation: Operation) -> ProviderRef:
    """The charge that ``operation`` is about; a creation starts without any."""
    if operation is CREATE:
        return ProviderRef("fake-chg-none")
    return fake().create_charge(make_request()).provider_ref


@pytest.mark.parametrize("operation", CALLS)
@pytest.mark.parametrize(
    "changes",
    [
        {"total": "1500.001"},
        {"total": "0.00"},
        {"total": "a lot"},
        {"expires": "2030-01-01T09:00:00"},
        {"expires": "tomorrow"},
        {"expires": "9999-12-31T23:59:59-03:00"},
    ],
)
def test_AC_ENG_33_invalid_reported_data_is_invalid_provider_response(
    operation: Operation, changes: dict[str, str]
) -> None:
    ref = existing(operation)
    world.script(operation, ChargeOutcome(changes=changes))
    with capture_logs() as logs, pytest.raises(engine.ProviderUnknown) as caught:
        CALLS[operation](ref)
    assert caught.value.reason is ErrorReason.INVALID_PROVIDER_RESPONSE
    assert not caught.value.retryable
    assert [log["reason"] for log in logs if log.get("alert")] == ["invalid_provider_response"]
    assert not any(value in repr((logs, caught.value)) for value in changes.values())


@pytest.mark.parametrize("operation", CALLS)
def test_AC_ENG_33_reported_1500_5_becomes_1500_50(operation: Operation) -> None:
    ref = existing(operation)
    world.script(operation, ChargeOutcome(changes={"total": "1500.5"}))
    charge = CALLS[operation](ref)
    assert charge is not None
    assert str(charge.amount) == "1500.50"
    assert type(charge.amount) is Decimal


@pytest.mark.parametrize("operation", CALLS)
def test_AC_ENG_25_fake_foreign_exception_mutating_vs_read(operation: Operation) -> None:
    ref = existing(operation)
    foreign = RuntimeError("fake-secret-detail")
    world.script(operation, foreign)
    with capture_logs() as logs, pytest.raises(Exception) as caught:  # noqa: PT011
        CALLS[operation](ref)
    alerts = [log["reason"] for log in logs if log.get("alert")]
    if operation.mutating:
        assert isinstance(caught.value, engine.ProviderUnknown)
        assert (caught.value.reason, alerts) == (ErrorReason.ADAPTER_ERROR, ["adapter_error"])
        assert "fake-secret-detail" not in repr((logs, caught.value))
    else:
        assert caught.value is foreign
        assert alerts == []
    assert world.operations[-1].operation is operation  # it failed, but the provider got it


@pytest.mark.parametrize("operation", [CREATE, CANCEL])
def test_RF_ENG_05_rejection_script(operation: Operation) -> None:
    ref = existing(operation)
    world.script(operation, engine.ProviderRejected(provider_code="fake"))
    with pytest.raises(engine.ProviderRejected) as caught:
        CALLS[operation](ref)
    assert caught.value.reason is ErrorReason.PROVIDER_REJECTED
    found = fake().find_charge("chg_01")  # nothing was created nor canceled
    assert (None if found is None else found.status) == (None if operation is CREATE else "pending")
    assert CALLS[operation](ref) is not None  # and the key can still be used
