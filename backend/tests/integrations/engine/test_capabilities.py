"""Capabilities, operations and the RN-ENG-13 table as data (SPEC-03, design.md §3.3).

The expected values are copied from the spec on purpose (RF-ENG-02, RN-ENG-06, RN-ENG-13): changing
the catalog or the table takes changing this file too. Pure: no Django, no network, no database.
"""

from __future__ import annotations

from apps.integrations.engine import (
    HOOKS_BY_CAPABILITY,
    IDEMPOTENCY_KEY_OPERATIONS,
    METHOD_CAPABILITY,
    MUTATING_OPERATIONS,
    OPERATION_CAPABILITY,
    PAYMENT_CAPABILITIES,
    Capability,
    ChargeMethod,
    Operation,
)


def test_AC_ENG_16_capability_values_are_the_seven_lowercase() -> None:
    assert {c.value for c in Capability} == {
        "qr_payment",
        "pos_payment",
        "cancel_charge",
        "refund",
        "payment_status",
        "webhooks",
        "pos_management",
    }
    assert len(Capability) == 7
    for capability in Capability:
        assert capability.value == capability.name.lower()
        assert str(capability) == capability.value


# RN-ENG-13, row by row. ``create_charge`` depends on the charge method; ``None`` = no capability.
SPEC_TABLE: dict[str, tuple[str, ...]] = {
    "qr_payment": ("create_charge/qr",),
    "pos_payment": ("create_charge/pos",),
    "payment_status": ("get_charge", "find_charge"),
    "cancel_charge": ("cancel_charge",),
    "refund": ("refund",),
    "webhooks": ("verify_webhook", "parse_webhook"),
    "pos_management": ("list_stores", "list_pos", "ensure_store", "ensure_pos"),
}
SPEC_NO_CAPABILITY = ("test_connection",)


def test_RN_ENG_13_operation_capability_table_matches_spec() -> None:
    assert {m.value for m in ChargeMethod} == {"qr", "pos"}
    assert {op.value for op in Operation} == {
        "test_connection",
        "create_charge",
        "get_charge",
        "find_charge",
        "cancel_charge",
        "refund",
        "verify_webhook",
        "parse_webhook",
        "list_stores",
        "list_pos",
        "ensure_store",
        "ensure_pos",
    }
    built: dict[str, set[str]] = {c.value: set() for c in Capability}
    no_capability: set[str] = set()
    for operation, capability in OPERATION_CAPABILITY.items():
        if capability is None:
            no_capability.add(operation.value)
        else:
            built[capability.value].add(operation.value)
    for method, capability in METHOD_CAPABILITY.items():
        built[capability.value].add(f"{Operation.CREATE_CHARGE.value}/{method.value}")
    assert built == {cap: set(ops) for cap, ops in SPEC_TABLE.items()}
    assert no_capability == set(SPEC_NO_CAPABILITY)
    # Every operation is in exactly one place: create_charge by method, the rest by operation.
    assert Operation.CREATE_CHARGE not in OPERATION_CAPABILITY
    assert set(OPERATION_CAPABILITY) | {Operation.CREATE_CHARGE} == set(Operation)
    assert set(METHOD_CAPABILITY) == set(ChargeMethod)
    charge_capabilities = frozenset({Capability.QR_PAYMENT, Capability.POS_PAYMENT})
    assert charge_capabilities == PAYMENT_CAPABILITIES


def test_RN_ENG_13_hooks_by_capability_cover_every_operation() -> None:
    assert set(HOOKS_BY_CAPABILITY) == set(Capability)
    expected: dict[Capability, set[str]] = {c: set() for c in Capability}
    for operation, capability in OPERATION_CAPABILITY.items():
        if capability is not None:
            expected[capability].add(f"_{operation.value}")
    for capability in METHOD_CAPABILITY.values():
        expected[capability].add(f"_{Operation.CREATE_CHARGE.value}")
    assert {c: set(hooks) for c, hooks in HOOKS_BY_CAPABILITY.items()} == expected
    every_hook = {hook for hooks in HOOKS_BY_CAPABILITY.values() for hook in hooks}
    # test_connection needs no capability: its hook is always required, never per capability.
    assert every_hook == {f"_{op.value}" for op in Operation if op is not Operation.TEST_CONNECTION}
    for hooks in HOOKS_BY_CAPABILITY.values():
        assert isinstance(hooks, tuple)
        assert len(hooks) == len(set(hooks))


def test_RN_ENG_05_mutating_and_idempotency_sets() -> None:
    mutating = frozenset(
        {
            Operation.CREATE_CHARGE,
            Operation.CANCEL_CHARGE,
            Operation.REFUND,
            Operation.ENSURE_STORE,
            Operation.ENSURE_POS,
        }
    )
    with_key = frozenset({Operation.CREATE_CHARGE, Operation.CANCEL_CHARGE, Operation.REFUND})
    assert mutating == MUTATING_OPERATIONS
    assert with_key == IDEMPOTENCY_KEY_OPERATIONS
    assert IDEMPOTENCY_KEY_OPERATIONS <= MUTATING_OPERATIONS
    assert isinstance(MUTATING_OPERATIONS, frozenset)
    assert isinstance(IDEMPOTENCY_KEY_OPERATIONS, frozenset)
    for operation in Operation:
        assert operation.mutating is (operation in MUTATING_OPERATIONS)
