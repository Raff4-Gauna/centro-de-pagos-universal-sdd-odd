"""The contract suite, on every registered adapter and the fake (SPEC-03 design §9; RN-ENG-21).

Parametrized by the codes of ``settings.INTEGRATIONS_PROVIDERS`` and ``fake``: a new adapter
runs every case as soon as it is registered, and fails until it has a harness.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.integrations.engine import BaseAdapter, Capability
from apps.integrations.providers.fake.variants import fake_adapter_class
from tests.integrations.contract import cases
from tests.integrations.contract.harnesses import (
    HARNESSES,
    FakeHarness,
    Harness,
    contract_adapters,
    missing_harnesses,
)

CODES = sorted(contract_adapters())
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
