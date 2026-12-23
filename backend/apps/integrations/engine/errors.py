"""Error taxonomy of the engine contract (SPEC-03, design.md §3.7; RN-ENG-05, RN-ENG-18).

Every provider error an adapter raises is an ``IntegrationError`` subclass with ``retryable``,
``provider_code`` and an optional ``provider_error_code``. ``str()``, ``repr()`` and ``args`` only
carry the class, the provider code and the reason: never text or a body from the provider (C-06).
Pure Python: no Django, no network.
"""

from __future__ import annotations

import re
from datetime import timedelta
from enum import StrEnum
from typing import ClassVar

from apps.integrations.engine.capabilities import Capability, Operation

# A provider error code is kept only if it looks like a code, so free text never reaches an error
# or a log (design §3.7).
_PROVIDER_ERROR_CODE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")


class ErrorReason(StrEnum):
    """Closed list of reasons; each fits 04's ``connection_reason`` varchar(48) (design §5)."""

    PROVIDER_AUTH_ERROR = "provider_auth_error"
    PROVIDER_VALIDATION = "provider_validation"
    IDEMPOTENCY_CONFLICT = "idempotency_conflict"
    TOO_MANY_RESOURCES = "too_many_resources"
    POS_STORE_MISMATCH = "pos_store_mismatch"
    CURRENCY_NOT_SUPPORTED = "currency_not_supported"
    EXPIRATION_OUT_OF_RANGE = "expiration_out_of_range"
    WEBHOOK_UNPARSEABLE = "webhook_unparseable"
    POS_REF_REQUIRED = "pos_ref_required"
    PROVIDER_REJECTED = "provider_rejected"
    CHARGE_NOT_CANCELABLE = "charge_not_cancelable"
    PROVIDER_NOT_FOUND = "provider_not_found"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    TIMEOUT = "timeout"
    CONNECTION_FAILED = "connection_failed"
    RESPONSE_UNREADABLE = "response_unreadable"
    PROVIDER_RATE_LIMITED = "provider_rate_limited"
    PROVIDER_UNKNOWN = "provider_unknown"
    ADAPTER_ERROR = "adapter_error"
    EXISTENCE_AMBIGUOUS = "existence_ambiguous"
    INVALID_PROVIDER_RESPONSE = "invalid_provider_response"
    CAPABILITY_NOT_SUPPORTED = "capability_not_supported"
    WEBHOOK_SIGNATURE_INVALID = "webhook_signature_invalid"
    WEBHOOK_TOO_OLD = "webhook_too_old"


def _safe_provider_error_code(value: object) -> str | None:
    """Return ``value`` if it is a well-formed provider error code; otherwise ``None``."""
    if isinstance(value, str) and _PROVIDER_ERROR_CODE.fullmatch(value):
        return value
    return None


class IntegrationError(Exception):
    """Base of the taxonomy (RN-ENG-05). Subclasses fix ``retryable`` and ``default_reason``."""

    retryable: ClassVar[bool]
    default_reason: ClassVar[ErrorReason]

    def __init__(
        self,
        *,
        provider_code: str,
        reason: ErrorReason | None = None,
        provider_error_code: str | None = None,
    ) -> None:
        self.provider_code = provider_code
        self.reason = reason if reason is not None else self.default_reason
        self.provider_error_code = _safe_provider_error_code(provider_error_code)
        super().__init__(self._render())

    def _render(self) -> str:
        return f"{type(self).__name__} provider={self.provider_code} reason={self.reason.value}"

    def __str__(self) -> str:
        return self._render()

    def __repr__(self) -> str:
        return self._render()


class ProviderAuthError(IntegrationError):
    retryable = False
    default_reason = ErrorReason.PROVIDER_AUTH_ERROR


class ProviderValidationError(IntegrationError):
    retryable = False
    default_reason = ErrorReason.PROVIDER_VALIDATION


class ProviderRejected(IntegrationError):  # noqa: N818 - name fixed by RN-ENG-05
    retryable = False
    default_reason = ErrorReason.PROVIDER_REJECTED


class ProviderNotFound(IntegrationError):  # noqa: N818 - name fixed by RN-ENG-05
    retryable = False
    default_reason = ErrorReason.PROVIDER_NOT_FOUND


class ProviderUnavailable(IntegrationError):  # noqa: N818 - name fixed by RN-ENG-05
    retryable = True
    default_reason = ErrorReason.PROVIDER_UNAVAILABLE


class ProviderRateLimited(IntegrationError):  # noqa: N818 - name fixed by RN-ENG-05
    """Rate limit hit; ``retry_after`` is the wait the provider reported, if any (RN-ENG-07)."""

    retryable = True
    default_reason = ErrorReason.PROVIDER_RATE_LIMITED

    def __init__(
        self,
        *,
        provider_code: str,
        reason: ErrorReason | None = None,
        provider_error_code: str | None = None,
        retry_after: timedelta | None = None,
    ) -> None:
        super().__init__(
            provider_code=provider_code, reason=reason, provider_error_code=provider_error_code
        )
        self.retry_after = retry_after


class ProviderUnknown(IntegrationError):  # noqa: N818 - name fixed by RN-ENG-05
    """Ambiguous result. Not retryable: the path after it is RN-ENG-11's, decided by SPEC-06."""

    retryable = False
    default_reason = ErrorReason.PROVIDER_UNKNOWN


class CapabilityNotSupported(IntegrationError):  # noqa: N818 - name fixed by RN-ENG-05
    """The adapter does not declare the capability the operation requires (RN-ENG-02)."""

    retryable = False
    default_reason = ErrorReason.CAPABILITY_NOT_SUPPORTED

    def __init__(
        self,
        *,
        provider_code: str,
        capability: Capability,
        operation: Operation,
        reason: ErrorReason | None = None,
        provider_error_code: str | None = None,
    ) -> None:
        super().__init__(
            provider_code=provider_code, reason=reason, provider_error_code=provider_error_code
        )
        self.capability = capability
        self.operation = operation


class WebhookVerificationError(IntegrationError):
    retryable = False
    default_reason = ErrorReason.WEBHOOK_SIGNATURE_INVALID


# The reasons ``ProviderUnknown`` uses (design §3.7); ``ambiguous_after_write`` keeps only these.
_UNKNOWN_REASONS = frozenset(
    {
        ErrorReason.PROVIDER_UNKNOWN,
        ErrorReason.TIMEOUT,
        ErrorReason.ADAPTER_ERROR,
        ErrorReason.EXISTENCE_AMBIGUOUS,
        ErrorReason.RESPONSE_UNREADABLE,
        ErrorReason.INVALID_PROVIDER_RESPONSE,
    }
)


def ambiguous_after_write(error: IntegrationError) -> ProviderUnknown:
    """The ``ProviderUnknown`` a retryable ``error`` becomes after a write (RN-ENG-05, Q-335 a)).

    Same ``reason`` if ``ProviderUnknown`` uses it, otherwise its default; a ``retry_after`` is
    dropped. Applied by the template method only (design §3.13), never by the HTTP client.
    """
    reason = error.reason if error.reason in _UNKNOWN_REASONS else None
    return ProviderUnknown(
        provider_code=error.provider_code,
        reason=reason,
        provider_error_code=error.provider_error_code,
    )


# Outside the taxonomy: they do not inherit from IntegrationError.


class ProviderNotRegistered(LookupError):  # noqa: N818 - name fixed by RF-ENG-01
    """The registry has no adapter for ``provider_code`` (RF-ENG-01)."""

    def __init__(self, *, provider_code: str) -> None:
        self.provider_code = provider_code
        super().__init__(f"ProviderNotRegistered provider={provider_code}")

    def __str__(self) -> str:
        return f"ProviderNotRegistered provider={self.provider_code}"


class ContractValueError(ValueError):
    """Invalid DTO or argument: a bug of the caller."""


class EngineConfigurationError(Exception):
    """Adapter or HTTP client declared wrong; the loader turns it into ``ImproperlyConfigured``."""


class AdapterContractError(Exception):
    """An adapter violated a postcondition of the contract: a bug of the adapter."""
