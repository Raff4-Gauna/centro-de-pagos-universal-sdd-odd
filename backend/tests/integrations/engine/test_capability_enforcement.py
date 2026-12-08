"""The engine checks the capability before the arguments, the hook and the network (RN-ENG-13)."""

from __future__ import annotations

import pytest

from apps.integrations.engine import Capability, CapabilityNotSupported, Operation
from tests.integrations.engine.stubs import ChargeStub, make_context, rejected_before_hook


@pytest.mark.parametrize(
    ("missing", "operation", "args"),
    [
        # Arguments that would fail too: the capability is checked first.
        (Capability.PAYMENT_STATUS, Operation.GET_CHARGE, [None]),
        (Capability.PAYMENT_STATUS, Operation.FIND_CHARGE, [None]),
    ],
)
def test_AC_ENG_16_charge_capabilities_enforced_before_hook(
    missing: Capability, operation: Operation, args: list[object]
) -> None:
    class Lacks(ChargeStub):
        capabilities = frozenset(Capability) - {missing}

    error = rejected_before_hook(CapabilityNotSupported, Lacks(make_context()), operation, *args)
    assert (error.capability, error.operation) == (missing, operation)
    assert error.provider_code == "stub"
