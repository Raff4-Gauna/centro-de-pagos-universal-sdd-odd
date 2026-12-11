"""The providers an organization may connect now (RF-INT-01, RN-INT-02, RNF-INT-07; design.md §3.6).

A provider is *enabled* when its adapter is in the registry of the process (``get_registry()``,
SPEC-03 RF-ENG-01) **and** its flag ``INTEGRATIONS_PROVIDER_<CODE>`` is on (off by default,
RNF-INT-07). Only the enabled ones appear in the catalog and only they admit a new integration
(AC-INT-26); turning a flag off hides the provider without touching its existing integrations
(Q-422).

- ``list_enabled_providers()``: the adapter classes of the enabled providers, by ``provider_code``.
- ``enabled_provider(code)``: the adapter class of that code, or ``None`` when it is not registered
  or its flag is off: the create service answers both the same (``not_available``, design.md §6.2).
- ``capabilities_of(integration)``: what the adapter of that integration declares (RN-INT-11,
  RF-INT-07), never a column of the database. Its flag does not matter (Q-422 a): an integration of
  a disabled provider keeps its capabilities); out of the registry it is empty, as in the
  representation of design.md §6.5 (``api/representation.py``).

Everything is read from class attributes (``display_name``, ``environments``, ``capabilities``,
``field_schema``): nothing instantiates an adapter, decrypts or calls a provider (design.md §3.6).
Nothing here reads the database: the catalog is the same for every organization.

The loader of the engine refuses to start with a registered adapter whose flag is missing
(AC-ENG-29); a registry built without it (``registry_override`` in the tests) may lack one, and a
provider without a flag is never enabled here (deny by default).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from apps.common import feature_flags
from apps.integrations.engine import BaseAdapter, Capability, ProviderNotRegistered, get_registry

if TYPE_CHECKING:
    from apps.integrations.models import Integration

# The same name the loader requires (``engine/loading.py``, RN-ENG-10).
FLAG_PREFIX = "INTEGRATIONS_PROVIDER_"


def provider_flag(provider_code: str) -> str:
    """The feature flag that gates ``provider_code`` (RNF-INT-07)."""
    return f"{FLAG_PREFIX}{provider_code.upper()}"


def _flag_is_on(provider_code: str) -> bool:
    try:
        return feature_flags.is_enabled(provider_flag(provider_code))
    except KeyError:  # not in the flag registry: never enabled
        return False


def enabled_provider(provider_code: str) -> type[BaseAdapter] | None:
    """The adapter of ``provider_code`` if it is registered and its flag is on, else ``None``."""
    try:
        adapter_cls = get_registry().get(provider_code)
    except ProviderNotRegistered:
        return None
    return adapter_cls if _flag_is_on(provider_code) else None


def list_enabled_providers() -> tuple[type[BaseAdapter], ...]:
    """Every enabled adapter, ordered by ``provider_code`` so the catalog is stable."""
    registry = get_registry()
    return tuple(registry.get(code) for code in sorted(registry.codes()) if _flag_is_on(code))


def capabilities_of(integration: Integration) -> frozenset[Capability]:
    """The capabilities the adapter of ``integration`` declares; empty if it is not registered."""
    try:
        adapter_cls = get_registry().get(integration.provider_code)
    except ProviderNotRegistered:
        return frozenset()
    return adapter_cls.capabilities
