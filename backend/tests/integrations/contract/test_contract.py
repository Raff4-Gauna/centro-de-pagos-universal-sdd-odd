"""The contract suite, on every registered adapter and the fake (SPEC-03 design §9; RN-ENG-21).

Parametrized by the codes of ``settings.INTEGRATIONS_PROVIDERS`` and ``fake``: a new adapter
runs every case as soon as it is registered, and fails until it has a harness.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping
from types import MappingProxyType

import pytest
import structlog
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    FieldMigration,
    FieldSection,
    StoredValue,
)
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
    add_has_statement,
    rename_fields,
)
from tests.integrations.contract import cases
from tests.integrations.contract.harnesses import (
    HARNESSES,
    FakeHarness,
    Harness,
    StoredSample,
    contract_adapters,
    missing_harnesses,
)

CODES = sorted(contract_adapters())
# Version 2 of the three-version fake: renamed, ``has_statement`` not added yet.
CONFIGURATION_V2 = {key: value for key, value in CONFIGURATION_V3.items() if key != "has_statement"}
# Registered by path in one test only: an adapter of the settings that has no harness.
Unharnessed = fake_adapter_class(provider_code="unharnessed")


@pytest.fixture(params=CODES)
def harness(request: pytest.FixtureRequest) -> Iterator[Harness]:
    """The harness of each code, with nothing left from another test."""
    found = HARNESSES.get(request.param)
    if found is None:
        pytest.fail(f"{request.param}: registered without a contract harness (RN-ENG-21)")
    found.reset()
    yield found
    found.reset()


def test_RN_ENG_21_every_contract_adapter_has_its_harness() -> None:
    assert missing_harnesses() == frozenset()
    for code, adapter_class in contract_adapters().items():
        assert HARNESSES[code].adapter_class is adapter_class


def test_RN_ENG_21_registered_adapter_without_harness_fails(settings: SettingsWrapper) -> None:
    settings.INTEGRATIONS_PROVIDERS = (f"{__name__}.Unharnessed",)
    assert missing_harnesses() == frozenset({"unharnessed"})
    with pytest.raises(AssertionError):
        test_RN_ENG_21_every_contract_adapter_has_its_harness()


def test_RN_ENG_21_undeclared_capability_is_skipped_with_reason() -> None:
    class WithoutPos(FakeHarness):
        adapter_class: type[BaseAdapter] = fake_adapter_class(
            capabilities=frozenset(Capability) - {Capability.POS_MANAGEMENT}
        )

    with pytest.raises(pytest.skip.Exception, match="does not declare pos_management"):
        cases.list_stores_is_a_read(WithoutPos())


def test_AC_ENG_09_every_registered_adapter_declares_valid_schema(harness: Harness) -> None:
    cases.schema_is_declared(harness.adapter_class)


def test_AC_ENG_11_test_connection_twice_same_result_without_mutation(harness: Harness) -> None:
    cases.connection_is_a_read(harness)


def test_AC_ENG_31_provider_idempotency_value_is_deterministic(harness: Harness) -> None:
    cases.idempotency_value_is_deterministic(harness)


def test_AC_ENG_12_list_stores_has_no_effects(harness: Harness) -> None:
    cases.list_stores_is_a_read(harness)


def test_AC_ENG_13_ensure_existing_resource_is_reused(harness: Harness) -> None:
    cases.ensure_store_reuses_existing(harness)


def test_AC_ENG_22_altered_byte_signature_rejected(harness: Harness) -> None:
    cases.altered_notice_is_rejected(harness)


def test_AC_ENG_23_raw_marker_absent(harness: Harness) -> None:
    cases.raw_marker_is_absent(harness)


def test_AC_ENG_37_every_version_has_a_stored_sample(harness: Harness) -> None:
    cases.every_version_has_a_sample(harness)


def test_AC_ENG_37_every_sample_reaches_current_schema_valid(
    harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    cases.every_sample_reaches_current(harness, caplog)


class MigratedHarness(FakeHarness):
    """The three-version adapter of ``tests/fakes/field_migrations.py``, a sample per version."""

    def __init__(
        self,
        adapter_class: type[BaseAdapter] = MIGRATED_ADAPTER,
        versions: tuple[int, ...] = (1, 2, 3),
    ) -> None:
        super().__init__()
        self.adapter_class = adapter_class
        self._versions = versions

    def stored_samples(self) -> Mapping[int, StoredSample]:
        by_version = {
            1: (CONFIGURATION_V1, CREDENTIALS_V1),
            2: (CONFIGURATION_V2, CREDENTIALS_V3),
            3: (CONFIGURATION_V3, CREDENTIALS_V3),
        }
        return {
            version: StoredSample(
                sections={
                    FieldSection.CREDENTIALS: by_version[version][1],
                    FieldSection.CONFIGURATION: by_version[version][0],
                    FieldSection.BRANCH_LINK: {"location": "Centro"},
                },
                secret_names=frozenset({"api_token"}),
            )
            for version in self._versions
        }


def test_AC_ENG_37_missing_sample_fails_the_suite() -> None:
    cases.every_version_has_a_sample(MigratedHarness())
    with pytest.raises(AssertionError, match="2"):
        cases.every_version_has_a_sample(MigratedHarness(versions=(1, 3)))


def test_AC_ENG_37_broken_step_fails_the_suite(caplog: pytest.LogCaptureFixture) -> None:
    cases.every_sample_reaches_current(MigratedHarness(), caplog)
    for broken in (RAISING_ADAPTER, FLOAT_ADAPTER):
        with pytest.raises(AssertionError) as raised:
            cases.every_sample_reaches_current(MigratedHarness(broken), caplog)
        assert STEP_MESSAGE not in str(raised.value)
        assert "12.5" not in str(raised.value)


def _logging_step(
    section: FieldSection, values: Mapping[str, StoredValue]
) -> dict[str, StoredValue]:
    logging.getLogger("tests.contract.step").debug("migrating")
    return rename_fields(section, values)


def _structlog_step(
    section: FieldSection, values: Mapping[str, StoredValue]
) -> dict[str, StoredValue]:
    structlog.get_logger("tests.contract.step").info("migrating")
    return rename_fields(section, values)


@pytest.mark.parametrize("step", [_logging_step, _structlog_step], ids=["logging", "structlog"])
def test_AC_ENG_37_step_that_logs_fails_the_suite(
    step: FieldMigration, caplog: pytest.LogCaptureFixture
) -> None:
    logs = fake_adapter_class(
        provider_code="fake_logs",
        field_schema=MIGRATED_SCHEMA,
        field_migrations=MappingProxyType({1: step, 2: add_has_statement}),
    )
    with pytest.raises(AssertionError, match="logged"):
        cases.every_sample_reaches_current(MigratedHarness(logs), caplog)
