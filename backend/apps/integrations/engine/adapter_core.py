"""What every template of ``BaseAdapter`` shares (SPEC-03 design §3.1, §3.4).

``AdapterCore`` has the declarations and the construction of an adapter; the functions check the
capability and run the hook. Apart from ``adapter.py`` so that a mixin with templates can use them.
Internal to the engine: an adapter inherits from ``BaseAdapter``.
Pure Python: no Django, no network.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import ClassVar

from apps.integrations.engine.capabilities import (
    METHOD_CAPABILITY,
    OPERATION_CAPABILITY,
    Capability,
    ChargeMethod,
    Operation,
)
from apps.integrations.engine.context import IntegrationContext, ProviderEnvironment
from apps.integrations.engine.dto import ProviderRef
from apps.integrations.engine.errors import CapabilityNotSupported, ContractValueError
from apps.integrations.engine.fields import FieldSchema
from apps.integrations.engine.operations import run_operation
from apps.integrations.engine.values import DurationRange, HttpTimeouts


class AdapterCore:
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

    def __init__(self, context: IntegrationContext) -> None:
        if not isinstance(context, IntegrationContext):
            raise ContractValueError("context: must be an IntegrationContext")
        self.context = context


def require_capability(
    adapter_cls: type[AdapterCore], operation: Operation, method: ChargeMethod | None = None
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


def require_ref(ref: object, *, field: str = "ref") -> None:
    if not isinstance(ref, ProviderRef):
        raise ContractValueError(f"{field}: must be a ProviderRef")


def run_hook[T](
    adapter: AdapterCore,
    operation: Operation,
    hook: Callable[[], T],
    idempotency_key: str | None = None,
) -> T:
    return run_operation(
        operation,
        hook,
        provider_code=type(adapter).provider_code,
        integration_id=adapter.context.integration_id,
        idempotency_key=idempotency_key,
    )
