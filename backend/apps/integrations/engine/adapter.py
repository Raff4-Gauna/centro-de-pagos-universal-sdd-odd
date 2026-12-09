"""``BaseAdapter``: the contract every provider adapter fulfils (SPEC-03 design §3.4, ADR-0012).

The public operations are template methods of the engine: they check the capability and the
arguments, then run the adapter's protected hook (``_test_connection``) through ``run_operation``.
An adapter implements hooks; a class that redefines a template can't be created (RN-ENG-02).
Pure Python: no Django, no network.
"""

from __future__ import annotations

import inspect
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from typing import final

from apps.integrations.engine.adapter_core import require_capability, require_ref, run_hook
from apps.integrations.engine.adapter_pos import PosTemplates
from apps.integrations.engine.capabilities import Operation
from apps.integrations.engine.context import ProviderEnvironment
from apps.integrations.engine.dto import (
    ChargeResult,
    ConnectionResult,
    ConnectionStatus,
    CreateChargeRequest,
    ProviderEvent,
    ProviderRef,
    RefundResult,
)
from apps.integrations.engine.errors import (
    ContractValueError,
    ErrorReason,
    ProviderAuthError,
    ProviderRateLimited,
    ProviderUnavailable,
    ProviderValidationError,
)
from apps.integrations.engine.fields import FieldIssue, FieldSection
from apps.integrations.engine.operations import (
    require_canceled,
    require_connected,
    require_nothing,
    require_result,
    require_same,
)
from apps.integrations.engine.values import (
    require_amount,
    require_external_reference,
    require_idempotency_key,
    require_utc,
)


class BaseAdapter(PosTemplates):
    """The operations of one provider for one integration; those of Stores and POS are inherited."""

    def __init_subclass__(cls) -> None:
        """Reject a class where an operation name resolves to anything but the engine's template.

        Looking at what the name resolves to, and not only at the class body, also catches a mixin
        placed before the adapter. Every ``Operation`` is the name of its template.
        """
        super().__init_subclass__()
        for operation in Operation:
            template = inspect.getattr_static(BaseAdapter, operation.value, None)
            if inspect.getattr_static(cls, operation.value, None) is not template:
                raise TypeError(
                    f"{cls.__name__}.{operation.value}: template method of the engine, "
                    f"implement _{operation.value} instead"
                )

    @final
    def test_connection(self) -> ConnectionStatus:
        """Check the credentials, without effects at the provider; always available (RF-ENG-07)."""
        operation = Operation.TEST_CONNECTION
        require_capability(type(self), operation)

        def hook() -> ConnectionStatus:
            status = require_result(operation, self._test_connection(), ConnectionStatus)
            return require_connected(operation, status)

        # Converted out here so that the operation log keeps the error and its reason.
        try:
            return run_hook(self, operation, hook)
        except ProviderAuthError as error:
            return ConnectionStatus(ConnectionResult.AUTH_INVALID, reason=error.reason)
        except (ProviderUnavailable, ProviderRateLimited) as error:
            return ConnectionStatus(ConnectionResult.UNREACHABLE, reason=error.reason)

    def _test_connection(self) -> ConnectionStatus:
        """Hook, required in every adapter: the registry rejects a class that keeps this one.

        Return only ``CONNECTED``; raise the typed error of a failure, which the template converts
        and logs. A returned failure is an ``AdapterContractError`` (design §3.4, Q-332).
        """
        raise NotImplementedError

    @final
    def create_charge(self, request: CreateChargeRequest) -> ChargeResult:
        """Create a charge; the result has the amount and currency the provider reports."""
        operation = Operation.CREATE_CHARGE
        # Before the capability, which depends on the method. The DTO validated its own fields.
        if not isinstance(request, CreateChargeRequest):
            raise ContractValueError("request: must be a CreateChargeRequest")
        require_capability(type(self), operation, request.method)
        _require_declared_terms(type(self), request)

        def hook() -> ChargeResult:
            charge = require_result(operation, self._create_charge(request), ChargeResult)
            returned, requested = charge.external_reference, request.external_reference
            require_same(operation, "external_reference", returned, requested)
            return charge

        return run_hook(self, operation, hook, request.idempotency_key)

    @final
    def get_charge(self, ref: ProviderRef) -> ChargeResult:
        """Read the charge ``ref``, with the refunds the provider reports (RN-ENG-16)."""
        operation = Operation.GET_CHARGE
        require_capability(type(self), operation)
        require_ref(ref)

        def hook() -> ChargeResult:
            charge = require_result(operation, self._get_charge(ref), ChargeResult)
            require_same(operation, "provider_ref", charge.provider_ref, ref)
            return charge

        return run_hook(self, operation, hook)

    @final
    def find_charge(self, external_reference: str) -> ChargeResult | None:
        """Find a charge by the core's reference; ``None`` if it was not created (RN-ENG-11).

        Several charges with it raise ``ProviderUnknown(existence_ambiguous)`` (Q-333).
        """
        operation = Operation.FIND_CHARGE
        require_capability(type(self), operation)
        require_external_reference(external_reference)

        def hook() -> ChargeResult | None:
            found = self._find_charge(external_reference)
            if found is None:
                return None
            charge = require_result(operation, found, ChargeResult)
            returned = charge.external_reference
            require_same(operation, "external_reference", returned, external_reference)
            return charge

        return run_hook(self, operation, hook)

    @final
    def cancel_charge(self, ref: ProviderRef, idempotency_key: str) -> ChargeResult:
        """Cancel ``ref``; a charge already closed is returned as it is (RN-ENG-19)."""
        operation = Operation.CANCEL_CHARGE
        require_capability(type(self), operation)
        require_ref(ref)
        require_idempotency_key(idempotency_key)

        def hook() -> ChargeResult:
            canceled = self._cancel_charge(ref, idempotency_key)
            charge = require_result(operation, canceled, ChargeResult)
            require_same(operation, "provider_ref", charge.provider_ref, ref)  # Q-330
            return require_canceled(charge, provider_code=type(self).provider_code)

        return run_hook(self, operation, hook, idempotency_key)

    @final
    def refund(self, ref: ProviderRef, amount: Decimal, idempotency_key: str) -> RefundResult:
        """Refund ``amount``, always explicit and never rounded (RN-ENG-14/16).

        The result has the amount the provider reports: the core compares it (Q-331).
        """
        operation = Operation.REFUND
        require_capability(type(self), operation)
        require_ref(ref)
        require_amount(amount)
        require_idempotency_key(idempotency_key)

        def hook() -> RefundResult:
            refunded = self._refund(ref, amount, idempotency_key)
            return require_result(operation, refunded, RefundResult)

        return run_hook(self, operation, hook, idempotency_key)

    @final
    def verify_webhook(
        self, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes, now: datetime
    ) -> None:
        """Return only if the notice is authentic and recent; any exception rejects it (RN-ENG-09).

        The hook gets the header names in lowercase.
        """
        operation = Operation.VERIFY_WEBHOOK
        require_capability(type(self), operation)
        lowered = _lowercase_names(_require_strings(headers, "headers"))
        _require_strings(query, "query")
        _require_bytes(raw_body)
        require_utc(now, field="now")

        def hook() -> None:
            # mypy knows that the hook returns nothing; an adapter may still do it.
            result: object = self._verify_webhook(lowered, query, raw_body, now)  # type: ignore[func-returns-value]
            require_nothing(operation, result)

        run_hook(self, operation, hook)

    @final
    def parse_webhook(self, raw_body: bytes) -> ProviderEvent:
        """Read a verified notice: it says what to look up, never a status (RN-ENG-17)."""
        operation = Operation.PARSE_WEBHOOK
        require_capability(type(self), operation)
        _require_bytes(raw_body)

        def hook() -> ProviderEvent:
            return require_result(operation, self._parse_webhook(raw_body), ProviderEvent)

        return run_hook(self, operation, hook)

    # Hooks of the capabilities in ``HOOKS_BY_CAPABILITY``: implement those of the declared ones.

    def _create_charge(self, request: CreateChargeRequest) -> ChargeResult:
        raise NotImplementedError

    def _get_charge(self, ref: ProviderRef) -> ChargeResult:
        raise NotImplementedError

    def _find_charge(self, external_reference: str) -> ChargeResult | None:
        """Several charges with that reference: ``ProviderUnknown(existence_ambiguous)`` (Q-333)."""
        raise NotImplementedError

    def _cancel_charge(self, ref: ProviderRef, idempotency_key: str) -> ChargeResult:
        raise NotImplementedError

    def _refund(self, ref: ProviderRef, amount: Decimal, idempotency_key: str) -> RefundResult:
        raise NotImplementedError

    def _verify_webhook(
        self, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes, now: datetime
    ) -> None:
        """Raise ``WebhookVerificationError`` if the signature or the age is wrong."""
        raise NotImplementedError

    def _parse_webhook(self, raw_body: bytes) -> ProviderEvent:
        raise NotImplementedError

    @classmethod
    def validate_fields(
        cls,
        section: FieldSection,
        values: Mapping[str, object],
        *,
        environment: ProviderEnvironment,
    ) -> tuple[FieldIssue, ...]:
        """Rules that cross fields of ``section``; an override must be pure (RF-ENG-06)."""
        return ()

    @classmethod
    def provider_idempotency_value(cls, idempotency_key: str) -> str:
        """What the provider receives for the key; an override must be deterministic (RN-ENG-06)."""
        return idempotency_key


def _require_declared_terms(adapter_cls: type[BaseAdapter], request: CreateChargeRequest) -> None:
    """Currency and expiration must be declared by the adapter; nothing declared, nothing passes."""
    allowed = adapter_cls.charge_expiration
    if request.currency not in adapter_cls.supported_currencies:
        reason = ErrorReason.CURRENCY_NOT_SUPPORTED
    elif allowed is None or not allowed.contains(request.expires_in):
        reason = ErrorReason.EXPIRATION_OUT_OF_RANGE
    else:
        return
    raise ProviderValidationError(provider_code=adapter_cls.provider_code, reason=reason)


def _require_bytes(raw_body: object) -> None:
    if not isinstance(raw_body, bytes):  # the signature covers the exact bytes received
        raise ContractValueError("raw_body: must be bytes")


def _require_strings(values: Mapping[str, str], field: str) -> Mapping[str, str]:
    if not isinstance(values, Mapping) or not all(
        isinstance(text, str) for item in values.items() for text in item
    ):
        raise ContractValueError(f"{field}: must be a mapping of str to str")
    return values


def _lowercase_names(headers: Mapping[str, str]) -> dict[str, str]:
    lowered = {name.lower(): value for name, value in headers.items()}
    if len(lowered) != len(headers):  # which of the two values was signed?
        raise ContractValueError("headers: repeated name")
    return lowered
