"""Charge templates of ``BaseAdapter``: arguments and postconditions (SPEC-03 design §3.4)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import ErrorReason, Operation, ProviderRef
from apps.integrations.engine import ProviderStatus as Status
from apps.integrations.engine.capabilities import IDEMPOTENCY_KEY_OPERATIONS
from tests.integrations.engine.stubs import (
    KEY,
    ChargeStub,
    make_context,
    make_request,
    rejected_before_hook,
)

REF = ProviderRef("pay-1")
AMOUNT = Decimal("1500.00")
PENDING = engine.ChargeResult(REF, "chg_01", Status.PENDING, AMOUNT, "ARS")
OTHER_REF = replace(PENDING, provider_ref=ProviderRef("pay-2"))
OTHER_REFERENCE = replace(PENDING, external_reference="chg_02")
REPORTED = replace(PENDING, amount=Decimal("999.99"), currency="USD")
REFUND = engine.RefundResult(ProviderRef("ref-1"), AMOUNT, engine.RefundStatus.PENDING)
# Looks like a good result, without the checks of the DTO.
LOOKALIKE = SimpleNamespace(provider_ref=REF, external_reference="chg_01", status=Status.CANCELED)
ARGS: dict[Operation, tuple[object, ...]] = {
    Operation.CREATE_CHARGE: (make_request(),),
    Operation.GET_CHARGE: (REF,),
    Operation.FIND_CHARGE: ("chg_01",),
    Operation.CANCEL_CHARGE: (REF, KEY),
    Operation.REFUND: (REF, AMOUNT, KEY),
}


class Shadowed(ChargeStub):
    """Wider declarations in the instance, which the engine must ignore."""

    def __init__(self, context: engine.IntegrationContext, **outcomes: object) -> None:
        super().__init__(context, **outcomes)
        wide = engine.DurationRange(timedelta(seconds=1), timedelta(days=365))
        vars(self).update(supported_currencies={"USD"}, charge_expiration=wide, provider_code="x")


def play(operation: Operation, outcome: object, *args: object) -> object:
    """Run the template with a hook that gives ``outcome``; the hook got the same arguments."""
    adapter = Shadowed(make_context(), **{operation.value: outcome})
    args = args or ARGS[operation]
    try:
        return getattr(adapter, operation)(*args)
    finally:
        ((called, received),) = adapter.calls
        assert called is operation
        assert list(map(id, received)) == list(map(id, args))


@pytest.mark.parametrize(
    ("operation", "outcome"),
    [
        (Operation.CREATE_CHARGE, PENDING),
        (Operation.GET_CHARGE, PENDING),
        (Operation.FIND_CHARGE, PENDING),
        (Operation.FIND_CHARGE, None),
        (Operation.CANCEL_CHARGE, PENDING),
        (Operation.REFUND, REFUND),
        # AC-ENG-18: the amount and the currency are the reported ones.
        (Operation.CREATE_CHARGE, REPORTED),
        (Operation.GET_CHARGE, REPORTED),
        (Operation.FIND_CHARGE, REPORTED),
    ],
)
def test_AC_ENG_18_templates_return_what_the_hook_reports(
    operation: Operation, outcome: object
) -> None:
    with capture_logs() as logs:
        assert play(operation, outcome) is outcome
    key = KEY if operation in IDEMPOTENCY_KEY_OPERATIONS else None
    (log,) = logs
    assert (log["operation"], log["outcome"]) == (operation.value, "ok")
    assert (log["idempotency_key"], log["provider_code"]) == (key, "stub")


def test_RN_ENG_16_refund_returns_the_reported_amount() -> None:
    reported = replace(REFUND, amount=Decimal("999.99"))  # not the requested one (Q-331)
    with capture_logs() as logs:
        assert play(Operation.REFUND, reported) is reported
    assert [log["outcome"] for log in logs] == ["ok"]


def test_AC_ENG_18_undeclared_currency_rejected_before_hook() -> None:
    args = (Shadowed(make_context()), Operation.CREATE_CHARGE, make_request(currency="USD"))
    error = rejected_before_hook(engine.ProviderValidationError, *args)
    assert (error.reason, error.provider_code) == (ErrorReason.CURRENCY_NOT_SUPPORTED, "stub")


def test_AC_ENG_19_expiration_out_of_range_rejected_before_hook() -> None:
    class Undeclared(ChargeStub):
        charge_expiration = None

    second = timedelta(seconds=1)
    shortest, longest = timedelta(minutes=1), timedelta(minutes=60)
    cases = ((Shadowed, shortest - second), (Shadowed, longest + second), (Undeclared, shortest))
    for adapter_cls, expires_in in cases:
        args = (adapter_cls(make_context()), Operation.CREATE_CHARGE)
        request = make_request(expires_in=expires_in)
        error = rejected_before_hook(engine.ProviderValidationError, *args, request)
        assert (error.reason, error.provider_code) == (ErrorReason.EXPIRATION_OUT_OF_RANGE, "stub")
    for expires_in in (shortest, longest):
        request = make_request(expires_in=expires_in)
        assert play(Operation.CREATE_CHARGE, PENDING, request) is PENDING


def assert_bad_argument(field: str, operation: Operation, *args: object) -> None:
    adapter = ChargeStub(make_context())
    error = rejected_before_hook(engine.ContractValueError, adapter, operation, *args)
    assert str(error).startswith(f"{field}: ")


@pytest.mark.parametrize(
    "amount",
    [*map(Decimal, ("1500.5", "1500.001", "0.00", "-1.00", "12345678901.23")), 1500.0, True],
)
def test_AC_ENG_17_refund_rejects_bad_amounts_before_hook(amount: object) -> None:
    assert_bad_argument("amount", Operation.REFUND, REF, amount, KEY)


def test_AC_ENG_20_refund_none_fails_before_hook() -> None:
    assert_bad_argument("amount", Operation.REFUND, REF, None, KEY)


@pytest.mark.parametrize("key", [None, "", "key-1", KEY.upper(), UUID(KEY)])
def test_RN_ENG_06_bad_idempotency_key_rejected_before_hook(key: object) -> None:
    assert_bad_argument("idempotency_key", Operation.CANCEL_CHARGE, REF, key)
    assert_bad_argument("idempotency_key", Operation.REFUND, REF, AMOUNT, key)


def test_RF_ENG_03_bad_request_rejected_before_hook() -> None:
    assert_bad_argument("request", Operation.CREATE_CHARGE, {"method": "qr"})


def test_RF_ENG_03_bad_reference_rejected_before_hook() -> None:
    for operation in (Operation.GET_CHARGE, Operation.CANCEL_CHARGE, Operation.REFUND):
        assert_bad_argument("ref", operation, "pay-1", *ARGS[operation][1:])
    for reference in (None, "", "chg.01", "a" * 65):
        assert_bad_argument("external_reference", Operation.FIND_CHARGE, reference)
    assert play(Operation.FIND_CHARGE, None, "a" * 64) is None


@pytest.mark.parametrize("status", list(Status))
def test_AC_ENG_24_cancel_postcondition_by_status(status: Status) -> None:
    charge = replace(PENDING, status=status)
    if status in {Status.CANCELED, Status.EXPIRED, Status.FAILED, Status.PENDING}:
        assert play(Operation.CANCEL_CHARGE, charge) is charge
        return
    error_class, reason = {
        Status.PAID: (engine.ProviderRejected, ErrorReason.CHARGE_NOT_CANCELABLE),
        Status.REFUNDED: (engine.ProviderRejected, ErrorReason.CHARGE_NOT_CANCELABLE),
        Status.PARTIALLY_REFUNDED: (engine.ProviderRejected, ErrorReason.CHARGE_NOT_CANCELABLE),
        Status.UNKNOWN: (engine.ProviderUnknown, ErrorReason.PROVIDER_UNKNOWN),
    }[status]
    with capture_logs() as logs, pytest.raises(error_class) as caught:
        play(Operation.CANCEL_CHARGE, charge)
    assert (caught.value.reason, caught.value.provider_code) == (reason, "stub")
    assert [(log["outcome"], log["reason"]) for log in logs] == [("error", reason.value)]


def with_unlisted_status() -> engine.ChargeResult:
    charge = replace(PENDING)
    object.__setattr__(charge, "status", "a_future_status")
    return charge


@pytest.mark.parametrize(
    ("operation", "outcome"),
    [
        (Operation.CREATE_CHARGE, OTHER_REFERENCE),
        (Operation.CREATE_CHARGE, LOOKALIKE),
        (Operation.CANCEL_CHARGE, with_unlisted_status()),  # never taken as canceled
        (Operation.CANCEL_CHARGE, LOOKALIKE),
        # Another charge says nothing about this one, whatever its status (Q-330).
        (Operation.CANCEL_CHARGE, replace(OTHER_REF, status=Status.CANCELED)),
        (Operation.CANCEL_CHARGE, replace(OTHER_REF, status=Status.PAID)),
        (Operation.REFUND, PENDING),
    ],
)
def test_RN_ENG_11_bad_result_of_a_mutation_is_unknown(
    operation: Operation, outcome: object
) -> None:
    with capture_logs() as logs, pytest.raises(engine.ProviderUnknown) as caught:
        play(operation, outcome)
    assert caught.value.reason is ErrorReason.ADAPTER_ERROR
    assert [log.get("outcome") for log in logs] == ["error", None]  # and its alert


@pytest.mark.parametrize(
    ("operation", "outcome", "message"),
    [
        (Operation.GET_CHARGE, OTHER_REF, "_get_charge: returned another provider_ref"),
        (Operation.GET_CHARGE, None, "_get_charge: must return a ChargeResult"),
        (
            Operation.FIND_CHARGE,
            OTHER_REFERENCE,
            "_find_charge: returned another external_reference",
        ),
        (Operation.FIND_CHARGE, {}, "_find_charge: must return a ChargeResult"),
    ],
)
def test_RF_ENG_03_get_and_find_postconditions_raise_adapter_contract_error(
    operation: Operation, outcome: object, message: str
) -> None:
    with capture_logs() as logs, pytest.raises(engine.AdapterContractError) as caught:
        play(operation, outcome)
    assert str(caught.value) == message
    assert [log["outcome"] for log in logs] == ["error"]
