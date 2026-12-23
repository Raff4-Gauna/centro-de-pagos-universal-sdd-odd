"""Fakes with other declarations (SPEC-03 design §3.9).

The declarations of an adapter are fixed class attributes (RN-ENG-02), so a test that needs other
ones asks for another class instead of changing ``FakeAdapter``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
from typing import TypedDict, Unpack

from apps.integrations.engine import (
    Capability,
    DurationRange,
    FieldMigration,
    FieldSchema,
    ProviderEnvironment,
)
from apps.integrations.providers.fake.adapter import FakeAdapter


class Declarations(TypedDict, total=False):
    """What a variant may change: the attributes of design §3.4 that the fake uses, and its own."""

    provider_code: str
    display_name: str
    environments: frozenset[ProviderEnvironment]
    capabilities: frozenset[Capability]
    field_schema: FieldSchema
    field_migrations: Mapping[int, FieldMigration]
    supported_currencies: frozenset[str]
    charge_expiration: DurationRange | None
    list_limit: int
    webhook_max_age: timedelta | None
    qr_requires_pos_ref: bool


def fake_adapter_class(**overrides: Unpack[Declarations]) -> type[FakeAdapter]:
    """A new subclass of ``FakeAdapter`` with ``overrides``; the registry is who validates them."""
    unknown = overrides.keys() - Declarations.__annotations__.keys()
    if unknown:  # a typo would leave the default and the test would prove nothing
        raise TypeError(f"not a declaration of the fake: {', '.join(sorted(unknown))}")
    return type("FakeVariant", (FakeAdapter,), dict(overrides))
