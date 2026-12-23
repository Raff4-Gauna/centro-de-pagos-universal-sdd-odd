"""Fakes whose field schema changed across versions (SPEC-03 design §3.6, ADR-0015).

``MIGRATED_ADAPTER`` is in version 3: 1->2 renames a ``configuration`` field and a non-secret one of
``credentials``; 2->3 adds a ``configuration`` field derived from what is stored. The broken
variants have a step that raises or one that returns a ``float``. Used by the tests of 03 and 04.
Only synthetic values.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from apps.integrations.engine import (
    FieldMigration,
    FieldSchema,
    FieldSection,
    FieldSpec,
    FieldType,
    StoredValue,
)
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class

# What a step that fails says: the tests check that it never reaches the error.
STEP_MESSAGE = "fake-step-leak-7f3a"

_BASE = FakeAdapter.field_schema
MIGRATED_SCHEMA = FieldSchema(
    credentials=(
        *_BASE.credentials,
        FieldSpec("account_label", FieldType.STRING, "Cuenta", required=False),
    ),
    configuration=(
        FieldSpec("statement_text", FieldType.STRING, "Texto del resumen", required=False),
        *(spec for spec in _BASE.configuration if spec.name != "statement_label"),
        FieldSpec("has_statement", FieldType.BOOLEAN, "Con texto en el resumen", required=False),
    ),
    branch_link=_BASE.branch_link,
    version=3,
)

# The same section in each version, as the tests store it.
CONFIGURATION_V1: Mapping[str, StoredValue] = MappingProxyType(
    {"statement_label": "fake label", "max_items": 10, "amount_hint": "12.50"}
)
CREDENTIALS_V1: Mapping[str, StoredValue] = MappingProxyType({"account_name": "fake-acct"})
CONFIGURATION_V3: Mapping[str, StoredValue] = MappingProxyType(
    {"statement_text": "fake label", "max_items": 10, "amount_hint": "12.50", "has_statement": True}
)
CREDENTIALS_V3: Mapping[str, StoredValue] = MappingProxyType({"account_label": "fake-acct"})


def _renamed(values: Mapping[str, StoredValue], old: str, new: str) -> dict[str, StoredValue]:
    result = dict(values)
    if old in result:
        result[new] = result.pop(old)
    return result


def rename_fields(
    section: FieldSection, values: Mapping[str, StoredValue]
) -> dict[str, StoredValue]:
    """1 -> 2."""
    if section is FieldSection.CONFIGURATION:
        return _renamed(values, "statement_label", "statement_text")
    if section is FieldSection.CREDENTIALS:
        return _renamed(values, "account_name", "account_label")
    return dict(values)


def add_has_statement(
    section: FieldSection, values: Mapping[str, StoredValue]
) -> dict[str, StoredValue]:
    """2 -> 3: derived from what is stored, so it is never missing."""
    result = dict(values)
    if section is FieldSection.CONFIGURATION:
        result["has_statement"] = values.get("statement_text") is not None
    return result


def raising_step(
    section: FieldSection, values: Mapping[str, StoredValue]
) -> dict[str, StoredValue]:
    raise ValueError(f"{STEP_MESSAGE} {dict(values)!r}")


def float_step(section: FieldSection, values: Mapping[str, StoredValue]) -> dict[str, StoredValue]:
    return {**values, "amount_hint": 12.5}  # type: ignore[dict-item]


MIGRATIONS: Mapping[int, FieldMigration] = MappingProxyType(
    {1: rename_fields, 2: add_has_statement}
)

MIGRATED_ADAPTER = fake_adapter_class(
    provider_code="fake_migrated", field_schema=MIGRATED_SCHEMA, field_migrations=MIGRATIONS
)
RAISING_ADAPTER = fake_adapter_class(
    provider_code="fake_raising",
    field_schema=MIGRATED_SCHEMA,
    field_migrations=MappingProxyType({1: rename_fields, 2: raising_step}),
)
FLOAT_ADAPTER = fake_adapter_class(
    provider_code="fake_float",
    field_schema=MIGRATED_SCHEMA,
    field_migrations=MappingProxyType({1: float_step, 2: add_has_statement}),
)
