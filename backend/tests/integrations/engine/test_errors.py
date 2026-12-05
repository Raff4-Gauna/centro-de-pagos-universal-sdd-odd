"""Error taxonomy of the engine contract (SPEC-03, design.md §3.7).

The classes, flags and reasons are copied from design §3.7 on purpose: changing the taxonomy takes
changing this file too. Pure: no Django, no network, no database.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from apps.integrations.engine import (
    AdapterContractError,
    Capability,
    CapabilityNotSupported,
    ContractValueError,
    EngineConfigurationError,
    ErrorReason,
    IntegrationError,
    Operation,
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

# Class -> (retryable, default reason), as in the design §3.7 table.
TAXONOMY: dict[type[IntegrationError], tuple[bool, str]] = {
    ProviderAuthError: (False, "provider_auth_error"),
    ProviderValidationError: (False, "provider_validation"),
    ProviderRejected: (False, "provider_rejected"),
    ProviderNotFound: (False, "provider_not_found"),
    ProviderUnavailable: (True, "provider_unavailable"),
    ProviderRateLimited: (True, "provider_rate_limited"),
    ProviderUnknown: (False, "provider_unknown"),
    CapabilityNotSupported: (False, "capability_not_supported"),
    WebhookVerificationError: (False, "webhook_signature_invalid"),
}

EXPECTED_REASONS = {
    "provider_auth_error",
    "provider_validation",
    "idempotency_conflict",
    "too_many_resources",
    "pos_store_mismatch",
    "currency_not_supported",
    "expiration_out_of_range",
    "webhook_unparseable",
    "pos_ref_required",
    "provider_rejected",
    "charge_not_cancelable",
    "provider_not_found",
    "provider_unavailable",
    "timeout",
    "connection_failed",
    "response_unreadable",
    "provider_rate_limited",
    "provider_unknown",
    "adapter_error",
    "existence_ambiguous",
    "invalid_provider_response",
    "capability_not_supported",
    "webhook_signature_invalid",
    "webhook_too_old",
}

PROVIDER_TEXT = "fake-secret-body {'detail': 'card 4509 rejected'}"


def _build(cls: type[IntegrationError], provider_error_code: str | None = None) -> IntegrationError:
    if cls is CapabilityNotSupported:
        return CapabilityNotSupported(
            provider_code="fake",
            capability=Capability.REFUND,
            operation=Operation.REFUND,
            provider_error_code=provider_error_code,
        )
    return cls(provider_code="fake", provider_error_code=provider_error_code)


@pytest.mark.parametrize("cls", list(TAXONOMY), ids=lambda c: c.__name__)
def test_AC_ENG_25_taxonomy_errors_are_integration_errors_with_retryable_and_provider_code(
    cls: type[IntegrationError],
) -> None:
    error = _build(cls, "cc_rejected_other")

    assert isinstance(error, IntegrationError)
    assert error.retryable is TAXONOMY[cls][0]
    assert error.provider_code == "fake"
    assert error.reason == ErrorReason(TAXONOMY[cls][1])
    assert error.provider_error_code == "cc_rejected_other"


def test_AC_ENG_25_explicit_reason_and_capability_attributes() -> None:
    error = ProviderValidationError(provider_code="fake", reason=ErrorReason.IDEMPOTENCY_CONFLICT)
    assert error.reason is ErrorReason.IDEMPOTENCY_CONFLICT
    assert error.retryable is False
    assert error.provider_error_code is None

    missing = CapabilityNotSupported(
        provider_code="fake", capability=Capability.REFUND, operation=Operation.REFUND
    )
    assert missing.capability is Capability.REFUND
    assert missing.operation is Operation.REFUND


def test_AC_ENG_25_only_unavailable_and_rate_limited_are_retryable() -> None:
    retryable = {cls for cls in TAXONOMY if _build(cls).retryable}
    assert retryable == {ProviderUnavailable, ProviderRateLimited}


def test_RN_ENG_11_provider_unknown_is_not_retryable() -> None:
    for reason in (
        ErrorReason.TIMEOUT,
        ErrorReason.ADAPTER_ERROR,
        ErrorReason.EXISTENCE_AMBIGUOUS,
        ErrorReason.INVALID_PROVIDER_RESPONSE,
    ):
        assert ProviderUnknown(provider_code="fake", reason=reason).retryable is False
    assert ProviderUnknown.retryable is False


def test_RN_ENG_07_rate_limited_carries_retry_after() -> None:
    error = ProviderRateLimited(provider_code="fake", retry_after=timedelta(seconds=30))
    assert error.retry_after == timedelta(seconds=30)
    assert ProviderRateLimited(provider_code="fake").retry_after is None


@pytest.mark.parametrize(
    "bad_code",
    [PROVIDER_TEXT, "has space", "", "x" * 65, "line\n", "código"],
)
def test_RN_ENG_18_str_and_repr_never_carry_provider_text(bad_code: str) -> None:
    error = ProviderRejected(provider_code="fake", provider_error_code=bad_code)

    assert error.provider_error_code is None
    expected = "ProviderRejected provider=fake reason=provider_rejected"
    assert str(error) == expected
    assert repr(error) == expected
    assert error.args == (expected,)
    for rendered in (str(error), repr(error), *map(str, error.args)):
        assert "fake-secret" not in rendered
        assert "4509" not in rendered


def test_RN_ENG_18_valid_provider_error_code_is_kept_but_not_rendered() -> None:
    error = ProviderUnknown(
        provider_code="fake", reason=ErrorReason.TIMEOUT, provider_error_code="E.503:x-1"
    )
    assert error.provider_error_code == "E.503:x-1"
    assert str(error) == "ProviderUnknown provider=fake reason=timeout"
    assert ProviderAuthError(provider_code="f", provider_error_code="a" * 64).provider_error_code


def test_RN_ENG_05_error_reasons_fit_connection_reason_column() -> None:
    assert {r.value for r in ErrorReason} == EXPECTED_REASONS
    assert all(len(r.value) <= 48 for r in ErrorReason)


def test_RN_ENG_05_errors_outside_the_taxonomy() -> None:
    not_registered = ProviderNotRegistered(provider_code="nope")
    assert isinstance(not_registered, LookupError)
    assert not_registered.provider_code == "nope"
    assert str(not_registered) == "ProviderNotRegistered provider=nope"
    assert issubclass(ContractValueError, ValueError)
    for cls in (
        ProviderNotRegistered,
        ContractValueError,
        EngineConfigurationError,
        AdapterContractError,
    ):
        assert not issubclass(cls, IntegrationError)
