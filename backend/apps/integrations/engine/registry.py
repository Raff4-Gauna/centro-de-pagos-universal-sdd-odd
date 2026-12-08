"""Which adapters this process knows, by ``provider_code`` (SPEC-03 design §3.8, RF-ENG-01).

There is no autodiscovery: the loader registers an explicit list when the app starts.
Pure Python: no Django, no network.
"""

from __future__ import annotations

import re

from apps.integrations.engine.adapter import BaseAdapter
from apps.integrations.engine.errors import EngineConfigurationError, ProviderNotRegistered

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
