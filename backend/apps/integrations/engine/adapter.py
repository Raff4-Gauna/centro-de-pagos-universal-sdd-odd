"""``BaseAdapter``: the contract every provider adapter fulfils (SPEC-03 design §3.4, ADR-0012).

The public operations are template methods of the engine: they check the capability and the
arguments, then run the adapter's protected hook (``_test_connection``) through ``run_operation``.
An adapter implements hooks; a class that redefines a template can't be created (RN-ENG-02).
Pure Python: no Django, no network.
"""

from __future__ import annotations

import inspect
from collections.abc import Mapping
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
from apps.integrations.engine.dto import ConnectionResult, ConnectionStatus
from apps.integrations.engine.errors import (
    AdapterContractError,
    CapabilityNotSupported,
    ContractValueError,
    ProviderAuthError,
    ProviderRateLimited,
    ProviderUnavailable,
)
from apps.integrations.engine.fields import FieldIssue, FieldSchema, FieldSection
from apps.integrations.engine.operations import run_operation
from apps.integrations.engine.values import DurationRange, HttpTimeouts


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
        require_capability(type(self), Operation.TEST_CONNECTION)

        def hook() -> ConnectionStatus:
            status: object = self._test_connection()
            if not isinstance(status, ConnectionStatus):
                raise AdapterContractError("_test_connection: must return a ConnectionStatus")
            return status

        # Converted out here so that the operation log keeps the error and its reason.
        try:
            return run_operation(
                Operation.TEST_CONNECTION,
                hook,
                provider_code=type(self).provider_code,
                integration_id=self.context.integration_id,
            )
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
