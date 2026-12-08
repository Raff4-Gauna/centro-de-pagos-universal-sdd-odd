"""Helpers to test with the integrations engine (SPEC-03 design §3.1). No DB, no network."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from apps.integrations.engine import BaseAdapter, ProviderRegistry
from apps.integrations.engine.registry import replace_registry


@contextmanager
def registry_override(*adapters: type[BaseAdapter]) -> Iterator[ProviderRegistry]:
    """The process knows only ``adapters`` inside the block; the previous registry comes back."""
    registry = ProviderRegistry()
    for adapter_cls in adapters:
        registry.register(adapter_cls)
    previous = replace_registry(registry)
    try:
        yield registry
    finally:
        replace_registry(previous)
