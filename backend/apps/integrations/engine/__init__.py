"""Integrations engine of SPEC-03: the contract every provider adapter fulfils (design.md §3.1).

04, 06 and 07 import only from this package, never from ``providers/``.
"""

from apps.integrations.engine.capabilities import (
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

__all__ = [
    "HOOKS_BY_CAPABILITY",
    "IDEMPOTENCY_KEY_OPERATIONS",
    "METHOD_CAPABILITY",
    "MUTATING_OPERATIONS",
    "OPERATION_CAPABILITY",
    "PAYMENT_CAPABILITIES",
    "Capability",
    "ChargeMethod",
    "Operation",
]
