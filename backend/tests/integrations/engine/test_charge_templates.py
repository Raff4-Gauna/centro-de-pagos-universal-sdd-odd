"""Charge templates of ``BaseAdapter``: arguments and postconditions (SPEC-03 design §3.4)."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import Operation, ProviderRef
from apps.integrations.engine import ProviderStatus as Status
from tests.integrations.engine.stubs import ChargeStub, make_context, rejected_before_hook

REF = ProviderRef("pay-1")
AMOUNT = Decimal("1500.00")
PENDING = engine.ChargeResult(REF, "chg_01", Status.PENDING, AMOUNT, "ARS")
OTHER_REF = replace(PENDING, provider_ref=ProviderRef("pay-2"))
OTHER_REFERENCE = replace(PENDING, external_reference="chg_02")
REPORTED = replace(PENDING, amount=Decimal("999.99"), currency="USD")
ARGS: dict[Operation, tuple[object, ...]] = {
    Operation.GET_CHARGE: (REF,),
    Operation.FIND_CHARGE: ("chg_01",),
}


def play(operation: Operation, outcome: object, *args: object) -> object:
    """Run the template with a hook that gives ``outcome``; the hook got the same arguments."""
    adapter = ChargeStub(make_context(), **{operation.value: outcome})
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
        (Operation.GET_CHARGE, PENDING),
        (Operation.FIND_CHARGE, PENDING),
        (Operation.FIND_CHARGE, None),
        # AC-ENG-18: the amount and the currency are the reported ones.
        (Operation.GET_CHARGE, REPORTED),
        (Operation.FIND_CHARGE, REPORTED),
    ],
)
def test_AC_ENG_18_templates_return_what_the_hook_reports(
    operation: Operation, outcome: object
) -> None:
    with capture_logs() as logs:
        assert play(operation, outcome) is outcome
    assert [(log["operation"], log["outcome"]) for log in logs] == [(operation.value, "ok")]


def assert_bad_argument(field: str, operation: Operation, *args: object) -> None:
    adapter = ChargeStub(make_context())
    error = rejected_before_hook(engine.ContractValueError, adapter, operation, *args)
    assert str(error).startswith(f"{field}: ")


def test_RF_ENG_03_bad_reference_rejected_before_hook() -> None:
    assert_bad_argument("ref", Operation.GET_CHARGE, "pay-1")
    for reference in (None, "", "chg.01", "a" * 65):
        assert_bad_argument("external_reference", Operation.FIND_CHARGE, reference)
    assert play(Operation.FIND_CHARGE, None, "a" * 64) is None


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
