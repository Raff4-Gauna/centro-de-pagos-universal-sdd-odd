"""Version of the field schema and ``migrate_fields`` (SPEC-03 design §3.6, AC-ENG-37, ADR-0015)."""

from __future__ import annotations

import traceback
from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType
from typing import Any

import pytest

from apps.integrations.engine import (
    ContractValueError,
    EngineConfigurationError,
    FieldMigration,
    FieldMigrationError,
    FieldSchema,
    FieldSection,
    ProviderRegistry,
    StoredValue,
    migrate_fields,
)
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from tests.fakes.field_migrations import (
    CONFIGURATION_V1,
    CONFIGURATION_V3,
    CREDENTIALS_V1,
    CREDENTIALS_V3,
    FLOAT_ADAPTER,
    MIGRATED_ADAPTER,
    MIGRATED_SCHEMA,
    RAISING_ADAPTER,
    STEP_MESSAGE,
)

CONFIGURATION = FieldSection.CONFIGURATION


def test_AC_ENG_37_schema_version_defaults_to_one_and_rejects_out_of_range() -> None:
    assert FieldSchema().version == 1
    assert FieldSchema(version=32767).version == 32767
    for bad in (0, -1, 32768, True, "2", 2.0, None):
        with pytest.raises(EngineConfigurationError) as caught:
            FieldSchema(version=bad)  # type: ignore[arg-type]
        assert str(caught.value) == "field_schema.version: must be an int from 1 to 32767"


def test_AC_ENG_37_migrate_applies_steps_in_order() -> None:
    assert migrate_fields(MIGRATED_ADAPTER, CONFIGURATION, CONFIGURATION_V1, from_version=1) == (
        CONFIGURATION_V3
    )
    credentials = FieldSection.CREDENTIALS
    assert migrate_fields(MIGRATED_ADAPTER, credentials, CREDENTIALS_V1, from_version=1) == (
        CREDENTIALS_V3
    )
    link = {"location": "fake-location"}
    assert migrate_fields(MIGRATED_ADAPTER, FieldSection.BRANCH_LINK, link, from_version=1) == link
    v2 = {"statement_text": None}
    expected = {"statement_text": None, "has_statement": False}
    assert migrate_fields(MIGRATED_ADAPTER, CONFIGURATION, v2, from_version=2) == expected

    calls: list[tuple[int, FieldSection, dict[str, StoredValue]]] = []

    def step(number: int) -> FieldMigration:
        def apply(
            section: FieldSection, values: Mapping[str, StoredValue]
        ) -> dict[str, StoredValue]:
            calls.append((number, section, dict(values)))
            return {**values, f"after_{number}": number}

        return apply

    recording = fake_adapter_class(
        field_schema=FieldSchema(version=4),
        field_migrations={number: step(number) for number in (3, 1, 2)},
    )
    result = migrate_fields(recording, CONFIGURATION, {"start": "x"}, from_version=1)
    assert result == {"start": "x", "after_1": 1, "after_2": 2, "after_3": 3}
    assert [(number, section) for number, section, _ in calls] == [
        (1, CONFIGURATION),
        (2, CONFIGURATION),
        (3, CONFIGURATION),
    ]
    assert calls[2][2] == {"start": "x", "after_1": 1, "after_2": 2}
    calls.clear()
    assert migrate_fields(recording, CONFIGURATION, {"a": 1}, from_version=3) == {
        "a": 1,
        "after_3": 3,
    }
    assert [number for number, _, _ in calls] == [3]


def test_AC_ENG_37_current_version_is_a_copy_without_steps() -> None:
    stored = {"statement_text": "fake label"}
    result = migrate_fields(MIGRATED_ADAPTER, CONFIGURATION, stored, from_version=3)
    assert result == stored
    assert result is not stored
    result["statement_text"] = "changed"
    assert stored == {"statement_text": "fake label"}


def test_AC_ENG_37_step_gets_a_read_only_copy() -> None:
    seen: list[Mapping[str, StoredValue]] = []

    def step(section: FieldSection, values: Mapping[str, StoredValue]) -> dict[str, StoredValue]:
        seen.append(values)
        with pytest.raises(TypeError):
            values["statement_label"] = "changed"  # type: ignore[index]
        return dict(values)

    adapter = fake_adapter_class(
        field_schema=FieldSchema(version=2), field_migrations=MappingProxyType({1: step})
    )
    stored = dict(CONFIGURATION_V1)
    result = migrate_fields(adapter, CONFIGURATION, stored, from_version=1)
    assert isinstance(seen[0], MappingProxyType)
    assert stored == CONFIGURATION_V1
    stored["max_items"] = 99  # the step saw a copy, not the caller's dict
    assert seen[0]["max_items"] == 10
    assert result == CONFIGURATION_V1
    result["max_items"] = 1
    assert stored["max_items"] == 99


def test_AC_ENG_37_step_exception_is_step_failed_without_values() -> None:
    with pytest.raises(FieldMigrationError) as caught:
        migrate_fields(RAISING_ADAPTER, CONFIGURATION, CONFIGURATION_V1, from_version=1)
    error = caught.value
    assert (error.section, error.from_version, error.to_version, error.kind) == (
        CONFIGURATION,
        2,
        3,
        "step_failed",
    )
    expected = "FieldMigrationError section=configuration from=2 to=3 kind=step_failed"
    assert str(error) == expected
    assert repr(error) == expected
    # Nothing keeps the exception of the step, not even hidden as ``from None`` would (C-06).
    assert error.__cause__ is None
    assert error.__context__ is None
    rendered = "".join(traceback.format_exception(error)) + repr(error.args)
    for leaked in (STEP_MESSAGE, "fake label", "ValueError"):
        assert leaked not in rendered
    assert not isinstance(error, ValueError)


@pytest.mark.parametrize(
    "bad",
    [
        {"amount_hint": 12.5},
        {"amount_hint": Decimal("12.50")},
        {"Bad": "x"},
        {"9lives": "x"},
        {1: "x"},
        {"nested": {"a": 1}},
        {"listed": ["a"]},
        [("max_items", 1)],
        None,
    ],
    ids=["float", "decimal", "upper", "digit", "int_key", "dict", "list", "not_mapping", "none"],
)
def test_AC_ENG_37_invalid_result_float_decimal_or_bad_name(bad: object) -> None:
    def broken(section: FieldSection, values: Mapping[str, StoredValue]) -> Any:
        return bad

    adapter = fake_adapter_class(
        field_schema=FieldSchema(version=2), field_migrations=MappingProxyType({1: broken})
    )
    with pytest.raises(FieldMigrationError) as caught:
        migrate_fields(adapter, CONFIGURATION, {"max_items": 1}, from_version=1)
    error = caught.value
    assert (error.from_version, error.to_version, error.kind) == (1, 2, "invalid_result")
    assert error.__cause__ is None
    assert error.__context__ is None
    assert str(error) == "FieldMigrationError section=configuration from=1 to=2 kind=invalid_result"


def test_AC_ENG_37_invalid_result_float_from_fake_variant() -> None:
    with pytest.raises(FieldMigrationError) as caught:
        migrate_fields(FLOAT_ADAPTER, CONFIGURATION, CONFIGURATION_V1, from_version=1)
    assert caught.value.kind == "invalid_result"
    assert "12.5" not in str(caught.value)


def test_AC_ENG_37_storable_values_are_accepted() -> None:
    fine: dict[str, StoredValue] = {"text": "x", "number": 1, "flag": False, "empty": None}
    adapter = fake_adapter_class(
        field_schema=FieldSchema(version=2),
        field_migrations=MappingProxyType({1: lambda section, values: MappingProxyType(fine)}),
    )
    assert migrate_fields(adapter, CONFIGURATION, {}, from_version=1) == fine


def test_AC_ENG_37_newer_than_adapter() -> None:
    for adapter_cls, stored in ((MIGRATED_ADAPTER, 4), (FakeAdapter, 2)):
        with pytest.raises(FieldMigrationError) as caught:
            migrate_fields(adapter_cls, CONFIGURATION, {"a": "b"}, from_version=stored)
        error = caught.value
        version = adapter_cls.field_schema.version
        assert (error.from_version, error.to_version, error.kind) == (
            stored,
            version,
            "newer_than_adapter",
        )
        assert str(error) == (
            f"FieldMigrationError section=configuration from={stored} to={version} "
            "kind=newer_than_adapter"
        )


@pytest.mark.parametrize("bad", [0, -1, True, "1", 1.0, None])
def test_AC_ENG_37_from_version_must_be_a_positive_int(bad: object) -> None:
    with pytest.raises(ContractValueError):
        migrate_fields(MIGRATED_ADAPTER, CONFIGURATION, {}, from_version=bad)  # type: ignore[arg-type]


def test_AC_ENG_37_section_must_be_a_field_section() -> None:
    with pytest.raises(ContractValueError):
        migrate_fields(MIGRATED_ADAPTER, "configuration", {}, from_version=1)  # type: ignore[arg-type]


def test_AC_ENG_37_fake_adapter_is_version_one_without_steps() -> None:
    assert FakeAdapter.field_schema.version == 1
    assert isinstance(FakeAdapter.field_migrations, MappingProxyType)
    assert dict(FakeAdapter.field_migrations) == {}
    stored = {"statement_label": "fake label"}
    assert migrate_fields(FakeAdapter, CONFIGURATION, stored, from_version=1) == stored
    registry = ProviderRegistry()
    for adapter_cls in (FakeAdapter, MIGRATED_ADAPTER, RAISING_ADAPTER, FLOAT_ADAPTER):
        registry.register(adapter_cls)
    assert MIGRATED_ADAPTER.field_schema is MIGRATED_SCHEMA
