"""Which adapters this process knows, by ``provider_code`` (SPEC-03 design §3.8, RF-ENG-01).

There is no autodiscovery: the loader registers an explicit list when the app starts.
Pure Python: no Django, no network.
"""

from __future__ import annotations

import inspect
import re
from collections.abc import Callable, Mapping
from datetime import timedelta
from types import MappingProxyType

from apps.integrations.engine.adapter import BaseAdapter
from apps.integrations.engine.capabilities import (
    HOOKS_BY_CAPABILITY,
    PAYMENT_CAPABILITIES,
    Capability,
    Operation,
)
from apps.integrations.engine.context import ProviderEnvironment
from apps.integrations.engine.errors import (
    ContractValueError,
    EngineConfigurationError,
    ProviderNotRegistered,
)
from apps.integrations.engine.fields import FieldSchema
from apps.integrations.engine.values import DurationRange, HttpTimeouts, require_currency

_PROVIDER_CODE = re.compile(r"[a-z][a-z0-9_]{1,31}")


class ProviderRegistry:
    """Adapter classes by code. A registered code always means the same class (RN-ENG-01)."""

    def __init__(self) -> None:
        self._adapters: dict[str, type[BaseAdapter]] = {}

    def register(self, adapter_cls: type[BaseAdapter]) -> None:
        """Add ``adapter_cls``, or raise ``EngineConfigurationError`` and leave everything as is."""
        if not isinstance(adapter_cls, type) or not issubclass(adapter_cls, BaseAdapter):
            raise EngineConfigurationError(
                f"{_name(adapter_cls)}: must be a subclass of BaseAdapter"
            )
        name = _name(adapter_cls)
        code = getattr(adapter_cls, "provider_code", None)  # only declared in BaseAdapter
        if not isinstance(code, str) or not _PROVIDER_CODE.fullmatch(code):
            raise EngineConfigurationError(f"{name}: invalid provider_code {code!r}")
        if code in self._adapters:
            registered = _name(self._adapters[code])
            raise EngineConfigurationError(
                f"{name}: provider_code {code!r} already registered by {registered}"
            )
        problem = _problem(adapter_cls)
        if problem is not None:
            raise EngineConfigurationError(f"{name} ({code}): {problem}")
        self._adapters[code] = adapter_cls

    def get(self, provider_code: str) -> type[BaseAdapter]:
        """The class registered with that code, or raise ``ProviderNotRegistered``."""
        try:
            return self._adapters[provider_code]
        except KeyError:
            raise ProviderNotRegistered(provider_code=provider_code) from None

    def codes(self) -> frozenset[str]:
        """The registered codes: a copy, which later registrations don't change."""
        return frozenset(self._adapters)


def _name(adapter_cls: object) -> str:
    """With the module: two providers may call their class the same."""
    cls = adapter_cls if isinstance(adapter_cls, type) else type(adapter_cls)
    return f"{cls.__module__}.{cls.__qualname__}"


def _is_set_of(value: object, item: type) -> bool:
    # By type: "refund" == Capability.REFUND, and a mutable set could change later (RN-ENG-02).
    return isinstance(value, frozenset) and all(isinstance(element, item) for element in value)


def _are_currencies(value: object) -> bool:
    if not isinstance(value, frozenset):
        return False
    try:
        return all(require_currency(currency) for currency in value)
    except ContractValueError:
        return False


# Class attribute of design §3.4 -> whether its value is valid, and what it must be.
_ATTRIBUTES: Mapping[str, tuple[Callable[[object], bool], str]] = MappingProxyType(
    {
        "display_name": (lambda v: isinstance(v, str) and bool(v.strip()), "a non-empty str"),
        "environments": (
            lambda v: bool(v) and _is_set_of(v, ProviderEnvironment),
            "a non-empty frozenset of ProviderEnvironment",
        ),
        "capabilities": (lambda v: _is_set_of(v, Capability), "a frozenset of Capability"),
        "field_schema": (lambda v: isinstance(v, FieldSchema), "a FieldSchema"),
        "supported_currencies": (_are_currencies, "a frozenset of ISO 4217 codes"),
        "charge_expiration": (
            lambda v: v is None or isinstance(v, DurationRange),
            "a DurationRange or None",
        ),
        "list_limit": (lambda v: type(v) is int and 1 <= v <= 10_000, "an int from 1 to 10000"),
        "webhook_max_age": (
            lambda v: v is None or (isinstance(v, timedelta) and v > timedelta(0)),
            "a positive timedelta or None",
        ),
        "http_timeouts": (
            lambda v: v is None or isinstance(v, HttpTimeouts),
            "an HttpTimeouts or None",
        ),
    }
)


def _problem(cls: type[BaseAdapter]) -> str | None:
    """The first thing wrong in the declaration of an adapter (design §3.8), or ``None``."""
    for attribute, (is_valid, expected) in _ATTRIBUTES.items():
        if not is_valid(getattr(cls, attribute, None)):
            return f"{attribute} must be {expected}"
    if cls.capabilities & PAYMENT_CAPABILITIES:
        if Capability.PAYMENT_STATUS not in cls.capabilities:  # C-04: nothing could confirm it
            return "a charge capability requires payment_status"
        if not cls.supported_currencies or cls.charge_expiration is None:
            return "a charge capability requires supported_currencies and charge_expiration"
    if Capability.WEBHOOKS in cls.capabilities and cls.webhook_max_age is None:
        return "webhooks requires webhook_max_age"
    if cls.field_schema.branch_link and Capability.POS_MANAGEMENT not in cls.capabilities:
        return "field_schema.branch_link requires pos_management"
    if not _is_complete_chain(cls.field_migrations, cls.field_schema.version):
        return "field_migrations must have one step for each version from 1 to N-1"
    # ``__init_subclass__`` only saw the class when it was created.
    for operation in Operation:
        if not _is_inherited(cls, operation.value):
            return f"{operation.value} is a template method of the engine"
    hooks = {hook for capability in cls.capabilities for hook in HOOKS_BY_CAPABILITY[capability]}
    for hook in ("_test_connection", *sorted(hooks)):
        implementation = None if _is_inherited(cls, hook) else getattr(cls, hook, None)
        abstract = getattr(implementation, "__isabstractmethod__", False)
        if not callable(implementation) or abstract:
            return f"{hook} is not implemented"
    return None


def _is_complete_chain(steps: object, version: int) -> bool:
    """Steps are never deleted: data stored in version 1 must always reach the current one."""
    if not isinstance(steps, Mapping):
        return False
    keys = list(steps)  # by type: True == 1, and "1" is not a version
    return (
        all(type(key) is int for key in keys)
        and set(keys) == set(range(1, version))
        and all(callable(step) for step in steps.values())
    )


def _is_inherited(cls: type[BaseAdapter], name: str) -> bool:
    """Whether ``name`` is still the one of ``BaseAdapter``, which has every template and hook."""
    return inspect.getattr_static(cls, name) is inspect.getattr_static(BaseAdapter, name)


_registry = ProviderRegistry()


def get_registry() -> ProviderRegistry:
    """The registry of the process. Ask for it on every use: the loader replaces it."""
    return _registry


def replace_registry(registry: ProviderRegistry) -> ProviderRegistry:
    """Make ``registry`` the one of the process and return the previous one.

    For the loader and the tests: a whole registry is swapped, never half of one.
    """
    global _registry
    previous, _registry = _registry, registry
    return previous
