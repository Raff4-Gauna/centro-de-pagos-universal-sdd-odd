"""The engine checks the capability before the arguments, the hook and the network (RN-ENG-13)."""

from __future__ import annotations

import socket
from decimal import Decimal

import pytest

from apps.integrations.engine import (
    Capability,
    CapabilityNotSupported,
    ChargeMethod,
    Operation,
    ProviderRef,
    RefundResult,
)
from tests.integrations.engine.stubs import (
    KEY,
    ChargeStub,
    make_context,
    make_request,
    rejected_before_hook,
)


def test_AC_ENG_02_refund_without_capability_never_calls_hook_nor_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_network(*args: object, **kwargs: object) -> None:
        pytest.fail("network used")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket, "socket", no_network)

    class Networked(ChargeStub):
        def _refund(self, ref: ProviderRef, amount: Decimal, idempotency_key: str) -> RefundResult:
            socket.create_connection(("provider.invalid", 443))
            return super()._refund(ref, amount, idempotency_key)

    class NoRefund(Networked):
        capabilities = frozenset(Capability) - {Capability.REFUND}

    args = (ProviderRef("pay-1"), Decimal("10.00"), KEY)
    with pytest.raises(pytest.fail.Exception, match="network used"):  # the guard does work
        Networked(make_context()).refund(*args)
    adapter = NoRefund(make_context())
    rejected_before_hook(CapabilityNotSupported, adapter, Operation.REFUND, *args)


@pytest.mark.parametrize(
    ("missing", "operation", "args"),
    [
        # Arguments that would fail too: the capability is checked first.
        *(
            (missing, Operation.CREATE_CHARGE, [make_request(method=method, currency="USD")])
            for missing, method in (
                (Capability.QR_PAYMENT, ChargeMethod.QR),
                (Capability.POS_PAYMENT, ChargeMethod.POS),
            )
        ),
        (Capability.PAYMENT_STATUS, Operation.GET_CHARGE, [None]),
        (Capability.PAYMENT_STATUS, Operation.FIND_CHARGE, [None]),
        (Capability.CANCEL_CHARGE, Operation.CANCEL_CHARGE, [None, None]),
        (Capability.REFUND, Operation.REFUND, [None, None, None]),
        (Capability.WEBHOOKS, Operation.VERIFY_WEBHOOK, [None, None, None, None]),
        (Capability.WEBHOOKS, Operation.PARSE_WEBHOOK, [None]),
        (Capability.POS_MANAGEMENT, Operation.LIST_POS, ["store-1"]),
        (Capability.POS_MANAGEMENT, Operation.ENSURE_STORE, [None]),
        (Capability.POS_MANAGEMENT, Operation.ENSURE_POS, [None]),
    ],
)
def test_AC_ENG_16_capabilities_enforced_before_hook(
    missing: Capability, operation: Operation, args: list[object]
) -> None:
    class Lacks(ChargeStub):
        capabilities = frozenset(Capability) - {missing}

    adapter = Lacks(make_context())
    vars(adapter)["capabilities"] = frozenset(Capability)  # only the class counts
    error = rejected_before_hook(CapabilityNotSupported, adapter, operation, *args)
    assert (error.capability, error.operation) == (missing, operation)
    assert error.provider_code == "stub"
