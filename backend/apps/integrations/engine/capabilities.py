"""Capabilities, charge methods and operations of the engine contract (SPEC-03, design.md §3.3).

The RN-ENG-13 table lives here as data: which capability each operation requires and which hooks an
adapter implements for each capability it declares. The engine checks the capability before calling
any hook (RN-ENG-02); the registry checks that the hooks of every declared capability exist.
Pure Python: no Django, no network.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType


class Capability(StrEnum):
    """What an adapter can do (RF-ENG-02). Serialized in lowercase, as in the glossary."""

    QR_PAYMENT = "qr_payment"
    POS_PAYMENT = "pos_payment"
    PAYMENT_STATUS = "payment_status"
    CANCEL_CHARGE = "cancel_charge"
    REFUND = "refund"
    WEBHOOKS = "webhooks"
    POS_MANAGEMENT = "pos_management"


class ChargeMethod(StrEnum):
    """Charge method of a ``CreateChargeRequest``: picks the capability of ``create_charge``."""

    QR = "qr"
    POS = "pos"


class Operation(StrEnum):
    """Name of an engine operation, as it appears in logs and errors."""

    TEST_CONNECTION = "test_connection"
    CREATE_CHARGE = "create_charge"
    GET_CHARGE = "get_charge"
    FIND_CHARGE = "find_charge"
    CANCEL_CHARGE = "cancel_charge"
    REFUND = "refund"
    VERIFY_WEBHOOK = "verify_webhook"
    PARSE_WEBHOOK = "parse_webhook"
    LIST_STORES = "list_stores"
    LIST_POS = "list_pos"
    ENSURE_STORE = "ensure_store"
    ENSURE_POS = "ensure_pos"

    @property
    def mutating(self) -> bool:
        """Whether the operation may create or change a resource at the provider (RN-ENG-05/11)."""
        return self in MUTATING_OPERATIONS


# Operations that may create or change a resource: a foreign exception there is wrapped in
# ProviderUnknown(adapter_error) and the core never retries blindly (RN-ENG-05, RN-ENG-11).
# ensure_* are mutating too: an error halfway does not say whether the resource was created.
MUTATING_OPERATIONS: frozenset[Operation] = frozenset(
    {
        Operation.CREATE_CHARGE,
        Operation.CANCEL_CHARGE,
        Operation.REFUND,
        Operation.ENSURE_STORE,
        Operation.ENSURE_POS,
    }
)

# Operations that receive an ``idempotency_key`` (RN-ENG-06). ensure_* are idempotent by
# ``external_key`` instead (RN-ENG-12, Q-312).
IDEMPOTENCY_KEY_OPERATIONS: frozenset[Operation] = frozenset(
    {Operation.CREATE_CHARGE, Operation.CANCEL_CHARGE, Operation.REFUND}
)

# RN-ENG-13: capability each operation requires; ``None`` = always available. ``create_charge`` is
# not here: its capability depends on the charge method (METHOD_CAPABILITY).
OPERATION_CAPABILITY: Mapping[Operation, Capability | None] = MappingProxyType(
    {
        Operation.TEST_CONNECTION: None,
        Operation.GET_CHARGE: Capability.PAYMENT_STATUS,
        Operation.FIND_CHARGE: Capability.PAYMENT_STATUS,
        Operation.CANCEL_CHARGE: Capability.CANCEL_CHARGE,
        Operation.REFUND: Capability.REFUND,
        Operation.VERIFY_WEBHOOK: Capability.WEBHOOKS,
        Operation.PARSE_WEBHOOK: Capability.WEBHOOKS,
        Operation.LIST_STORES: Capability.POS_MANAGEMENT,
        Operation.LIST_POS: Capability.POS_MANAGEMENT,
        Operation.ENSURE_STORE: Capability.POS_MANAGEMENT,
        Operation.ENSURE_POS: Capability.POS_MANAGEMENT,
    }
)

# RN-ENG-13: capability that ``create_charge`` requires for each charge method.
METHOD_CAPABILITY: Mapping[ChargeMethod, Capability] = MappingProxyType(
    {
        ChargeMethod.QR: Capability.QR_PAYMENT,
        ChargeMethod.POS: Capability.POS_PAYMENT,
    }
)

# Charge capabilities: declaring one without PAYMENT_STATUS is rejected at startup
# (RN-ENG-13, C-04).
PAYMENT_CAPABILITIES: frozenset[Capability] = frozenset(METHOD_CAPABILITY.values())

# Hooks an adapter implements for each capability it declares (design.md §3.3). ``_test_connection``
# is always required and belongs to no capability. A new operation = new hook + new capability here
# (RN-ENG-21).
HOOKS_BY_CAPABILITY: Mapping[Capability, tuple[str, ...]] = MappingProxyType(
    {
        Capability.QR_PAYMENT: ("_create_charge",),
        Capability.POS_PAYMENT: ("_create_charge",),
        Capability.PAYMENT_STATUS: ("_get_charge", "_find_charge"),
        Capability.CANCEL_CHARGE: ("_cancel_charge",),
        Capability.REFUND: ("_refund",),
        Capability.WEBHOOKS: ("_verify_webhook", "_parse_webhook"),
        Capability.POS_MANAGEMENT: ("_list_stores", "_list_pos", "_ensure_store", "_ensure_pos"),
    }
)
