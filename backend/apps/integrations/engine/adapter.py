"""``BaseAdapter``: the contract every provider adapter fulfils (SPEC-03 design §3.4, ADR-0012).

The public operations are template methods of the engine: they check the capability and the
arguments, then run the adapter's protected hook (``_test_connection``) through ``run_operation``.
An adapter implements hooks; a class that redefines a template can't be created (RN-ENG-02).
Pure Python: no Django, no network.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import ClassVar, final

from apps.integrations.engine.capabilities import (
    METHOD_CAPABILITY,
    OPERATION_CAPABILITY,
    Capability,
    ChargeMethod,
    Operation,
)
from apps.integrations.engine.context import IntegrationContext, ProviderEnvironment
from apps.integrations.engine.dto import (
    ChargeResult,
    ConnectionResult,
    ConnectionStatus,
    ProviderRef,
)
from apps.integrations.engine.errors import (
    CapabilityNotSupported,
    ContractValueError,
    ProviderAuthError,
    ProviderRateLimited,
    ProviderUnavailable,
)
from apps.integrations.engine.fields import FieldIssue, FieldSchema, FieldSection
from apps.integrations.engine.operations import require_result, require_same, run_operation
from apps.integrations.engine.values import DurationRange, HttpTimeouts, require_external_reference


class BaseAdapter:
    """One provider for one integration. The registry validates the class attributes (§3.8)."""

    provider_code: ClassVar[str]
    display_name: ClassVar[str]
    environments: ClassVar[frozenset[ProviderEnvironment]]
    capabilities: ClassVar[frozenset[Capability]]
    field_schema: ClassVar[FieldSchema]
    supported_currencies: ClassVar[frozenset[str]] = frozenset()
    charge_expiration: ClassVar[DurationRange | None] = None
    list_limit: ClassVar[int] = 500
    webhook_max_age: ClassVar[timedelta | None] = None
    http_timeouts: ClassVar[HttpTimeouts | None] = None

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

    def __init__(self, context: IntegrationContext) -> None:
        if not isinstance(context, IntegrationContext):
            raise ContractValueError("context: must be an IntegrationContext")
        self.context = context

    @final
    def test_connection(self) -> ConnectionStatus:
        """Check the credentials, without effects at the provider; always available (RF-ENG-07)."""
        operation = Operation.TEST_CONNECTION
        require_capability(type(self), operation)

        def hook() -> ConnectionStatus:
            return require_result(operation, self._test_connection(), ConnectionStatus)

        # Converted out here so that the operation log keeps the error and its reason.
        try:
            return _run(self, operation, hook)
        except ProviderAuthError as error:
            return ConnectionStatus(ConnectionResult.AUTH_INVALID, reason=error.reason)
        except (ProviderUnavailable, ProviderRateLimited) as error:
            return ConnectionStatus(ConnectionResult.UNREACHABLE, reason=error.reason)

    def _test_connection(self) -> ConnectionStatus:
        """Hook, required in every adapter: the registry rejects a class that keeps this one.

        Return only ``CONNECTED``; raise the typed error of a failure, which the template converts
        and logs (design §3.4).
        """
        raise NotImplementedError

    @final
    def get_charge(self, ref: ProviderRef) -> ChargeResult:
        """Read the charge ``ref``, with the refunds the provider reports (RN-ENG-16)."""
        operation = Operation.GET_CHARGE
        require_capability(type(self), operation)
        _require_ref(ref)

        def hook() -> ChargeResult:
            charge = require_result(operation, self._get_charge(ref), ChargeResult)
            require_same(operation, "provider_ref", charge.provider_ref, ref)
            return charge

        return _run(self, operation, hook)

    @final
    def find_charge(self, external_reference: str) -> ChargeResult | None:
        """Find a charge by the core's reference; ``None`` if it was not created (RN-ENG-11)."""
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

        return _run(self, operation, hook)

    # Hooks of the capabilities in ``HOOKS_BY_CAPABILITY``: implement those of the declared ones.

    def _get_charge(self, ref: ProviderRef) -> ChargeResult:
        raise NotImplementedError

    def _find_charge(self, external_reference: str) -> ChargeResult | None:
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


def require_capability(
    adapter_cls: type[BaseAdapter], operation: Operation, method: ChargeMethod | None = None
) -> None:
    """Raise ``CapabilityNotSupported`` if the adapter lacks what ``operation`` needs (RN-ENG-13).

    A function and not a method, so an adapter can't override it. ``create_charge`` needs its
    ``method``: without one the lookup raises ``KeyError`` instead of letting the call through.
    """
    if operation is Operation.CREATE_CHARGE and method is not None:
        capability: Capability | None = METHOD_CAPABILITY[method]
    else:
        capability = OPERATION_CAPABILITY[operation]
    if capability is not None and capability not in adapter_cls.capabilities:
        raise CapabilityNotSupported(
            provider_code=adapter_cls.provider_code, capability=capability, operation=operation
        )


def _require_ref(ref: object) -> None:
    if not isinstance(ref, ProviderRef):
        raise ContractValueError("ref: must be a ProviderRef")


def _run[T](adapter: BaseAdapter, operation: Operation, hook: Callable[[], T]) -> T:
    return run_operation(
        operation,
        hook,
        provider_code=type(adapter).provider_code,
        integration_id=adapter.context.integration_id,
    )
