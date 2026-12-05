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
from apps.integrations.engine.errors import (
    AdapterContractError,
    CapabilityNotSupported,
    ContractValueError,
    EngineConfigurationError,
    ErrorReason,
    IntegrationError,
    ProviderAuthError,
    ProviderNotFound,
    ProviderNotRegistered,
    ProviderRateLimited,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
    WebhookVerificationError,
)

__all__ = [
    "HOOKS_BY_CAPABILITY",
    "IDEMPOTENCY_KEY_OPERATIONS",
    "METHOD_CAPABILITY",
    "MUTATING_OPERATIONS",
    "OPERATION_CAPABILITY",
    "PAYMENT_CAPABILITIES",
    "AdapterContractError",
    "Capability",
    "CapabilityNotSupported",
    "ChargeMethod",
    "ContractValueError",
    "EngineConfigurationError",
    "ErrorReason",
    "IntegrationError",
    "Operation",
    "ProviderAuthError",
    "ProviderNotFound",
    "ProviderNotRegistered",
    "ProviderRateLimited",
    "ProviderRejected",
    "ProviderUnavailable",
    "ProviderUnknown",
    "ProviderValidationError",
    "WebhookVerificationError",
]
