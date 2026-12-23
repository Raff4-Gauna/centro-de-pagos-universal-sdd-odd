"""Stored sections carried to the current schema (``domain/field_data.py``): AC-INT-47 and AC-INT-49
(domain), RN-INT-28, design.md §12.3 and §12.4, ADR-0015.

Pure: no database. The adapters are the fakes of ``tests/fakes/field_migrations.py`` (version 3) and
local variants; the values are synthetic (``fake-…``, C-06).
"""

from __future__ import annotations

import traceback
from collections.abc import Mapping
from types import MappingProxyType

import pytest

from apps.integrations.domain.field_data import (
    FieldDataOutdated,
    current_section,
    declared_only,
)
from apps.integrations.engine import (
    BaseAdapter,
    FieldSchema,
    FieldSection,
    FieldSpec,
    FieldType,
    StoredValue,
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
    MIGRATIONS,
    RAISING_ADAPTER,
    STEP_MESSAGE,
    add_has_statement,
)

CONFIGURATION = FieldSection.CONFIGURATION
CREDENTIALS = FieldSection.CREDENTIALS
TOKEN_SET = frozenset({"api_token"})
CLEAR_SECRET = "fake-clear-secret-0042"  # noqa: S105 - synthetic, not a credential

# Version 2 of a schema whose configuration gained a required field no step fills.
REQUIRED_ADAPTER = fake_adapter_class(
    provider_code="fake_required",
    field_schema=FieldSchema(
        credentials=MIGRATED_SCHEMA.credentials,
        configuration=(
            *MIGRATED_SCHEMA.configuration,
            FieldSpec("store_code", FieldType.STRING, "Código de tienda"),
        ),
        version=2,
    ),
    field_migrations=MappingProxyType({1: MIGRATIONS[1]}),
)


def _assert_outdated(
    error: FieldDataOutdated,
    expected: tuple[FieldSection, int, int, str],
    *leaked: str,
) -> None:
    assert (error.section, error.from_version, error.to_version, error.kind) == expected
    section, from_version, to_version, kind = expected
    text = (
        f"FieldDataOutdated section={section.value} from={from_version} to={to_version} kind={kind}"
    )
    assert str(error) == text
    assert repr(error) == text
    # Raised outside the ``except`` block: nothing keeps the engine's error nor the step's (C-06).
    assert error.__cause__ is None
    assert error.__context__ is None
    rendered = "".join(traceback.format_exception(error)) + repr(error.args)
    for value in (*leaked, STEP_MESSAGE, "ValueError", "FieldMigrationError"):
        assert value not in rendered


def test_AC_INT_47_chain_one_to_three_renames_and_derives() -> None:
    stored_configuration = dict(CONFIGURATION_V1)
    stored_credentials = dict(CREDENTIALS_V1)

    configuration = current_section(
        MIGRATED_ADAPTER, CONFIGURATION, stored_configuration, stored_version=1
    )
    credentials = current_section(
        MIGRATED_ADAPTER, CREDENTIALS, stored_credentials, stored_version=1, secret_names=TOKEN_SET
    )

    assert configuration == CONFIGURATION_V3
    assert credentials == CREDENTIALS_V3
    # The decimal stays its written text (C-02): storable, never a ``Decimal`` nor a ``float``.
    assert type(configuration["amount_hint"]) is str
    # Reading never writes: what was stored is untouched.
    assert stored_configuration == CONFIGURATION_V1
    assert stored_credentials == CREDENTIALS_V1


def test_AC_INT_47_current_version_validates_without_steps() -> None:
    # The steps of RAISING_ADAPTER fail: none runs when the stored version is the current one.
    stored = dict(CONFIGURATION_V3)
    assert current_section(RAISING_ADAPTER, CONFIGURATION, stored, stored_version=3) == stored
    assert (
        current_section(
            RAISING_ADAPTER, CREDENTIALS, CREDENTIALS_V3, stored_version=3, secret_names=TOKEN_SET
        )
        == CREDENTIALS_V3
    )
    assert current_section(FakeAdapter, CONFIGURATION, {"max_items": 5}, stored_version=1) == {
        "max_items": 5
    }
    # Validated as well: a schema changed without raising its version fails closed.
    with pytest.raises(FieldDataOutdated) as caught:
        current_section(
            RAISING_ADAPTER, CONFIGURATION, {**stored, "max_items": "10"}, stored_version=3
        )
    _assert_outdated(caught.value, (CONFIGURATION, 3, 3, "invalid_result"))


def test_AC_INT_47_optional_empty_values_are_left_out() -> None:
    stored: Mapping[str, StoredValue] = {"max_items": 10, "statement_text": "", "amount_hint": None}
    assert current_section(MIGRATED_ADAPTER, CONFIGURATION, stored, stored_version=3) == {
        "max_items": 10
    }


def test_AC_INT_49_step_failure_is_outdated_without_values() -> None:
    with pytest.raises(FieldDataOutdated) as caught:
        current_section(RAISING_ADAPTER, CONFIGURATION, CONFIGURATION_V1, stored_version=1)
    _assert_outdated(caught.value, (CONFIGURATION, 2, 3, "step_failed"), "fake label")
    assert not isinstance(caught.value, ValueError)


# (adapter, section, stored values, stored version, secret names): each one is ``invalid_result``.
INVALID_CASES = {
    "unknown_field_current": (
        MIGRATED_ADAPTER,
        CONFIGURATION,
        {**CONFIGURATION_V3, "legacy_code": "fake-legacy"},
        3,
        frozenset(),
    ),
    "unknown_field_after_steps": (
        MIGRATED_ADAPTER,
        CONFIGURATION,
        {**CONFIGURATION_V1, "legacy_code": "fake-legacy"},
        1,
        frozenset(),
    ),
    "now_secret_current": (
        MIGRATED_ADAPTER,
        CREDENTIALS,
        {**CREDENTIALS_V3, "webhook_secret": CLEAR_SECRET},
        3,
        TOKEN_SET,
    ),
    "now_secret_after_steps": (
        MIGRATED_ADAPTER,
        CREDENTIALS,
        {**CREDENTIALS_V1, "api_token": CLEAR_SECRET},
        1,
        TOKEN_SET,
    ),
    "required_missing": (REQUIRED_ADAPTER, CONFIGURATION, CONFIGURATION_V1, 1, frozenset()),
    "wrong_type_current": (
        MIGRATED_ADAPTER,
        CONFIGURATION,
        {**CONFIGURATION_V3, "has_statement": "yes"},
        3,
        frozenset(),
    ),
    "out_of_range_after_steps": (
        MIGRATED_ADAPTER,
        CONFIGURATION,
        {**CONFIGURATION_V1, "max_items": 1000},
        1,
        frozenset(),
    ),
    "secret_required_missing": (
        MIGRATED_ADAPTER,
        CREDENTIALS,
        CREDENTIALS_V1,
        1,
        frozenset({"webhook_secret"}),
    ),
    "float_from_step": (FLOAT_ADAPTER, CONFIGURATION, CONFIGURATION_V1, 1, frozenset()),
    "float_current": (
        MIGRATED_ADAPTER,
        CONFIGURATION,
        {**CONFIGURATION_V3, "amount_hint": 12.5},
        3,
        frozenset(),
    ),
}


@pytest.mark.parametrize(
    ("adapter", "section", "stored", "version", "secrets"),
    INVALID_CASES.values(),
    ids=INVALID_CASES.keys(),
)
def test_AC_INT_49_invalid_result_cases(
    adapter: type[BaseAdapter],
    section: FieldSection,
    stored: Mapping[str, StoredValue],
    version: int,
    secrets: frozenset[str],
) -> None:
    before = dict(stored)
    with pytest.raises(FieldDataOutdated) as caught:
        current_section(adapter, section, stored, stored_version=version, secret_names=secrets)
    error = caught.value
    assert error.kind == "invalid_result"
    assert error.section is section
    names = [str(name) for name in stored] + sorted(secrets)
    values = [str(value) for value in stored.values()]
    _assert_outdated(error, (section, error.from_version, error.to_version, "invalid_result"))
    for leaked in (*names, *values, CLEAR_SECRET):
        assert leaked not in str(error)
    assert dict(stored) == before


def test_AC_INT_49_validation_failure_spans_stored_to_current() -> None:
    with pytest.raises(FieldDataOutdated) as caught:
        current_section(MIGRATED_ADAPTER, CREDENTIALS, CREDENTIALS_V1, stored_version=1)
    _assert_outdated(caught.value, (CREDENTIALS, 1, 3, "invalid_result"))


def test_AC_INT_49_newer_than_adapter() -> None:
    with pytest.raises(FieldDataOutdated) as caught:
        current_section(MIGRATED_ADAPTER, CONFIGURATION, CONFIGURATION_V3, stored_version=4)
    _assert_outdated(caught.value, (CONFIGURATION, 4, 3, "newer_than_adapter"), "fake label")


def test_RN_INT_28_step_never_sees_secret_values() -> None:
    secret_specs = {spec.name for spec in MIGRATED_SCHEMA.credentials if spec.secret}
    seen: list[dict[str, StoredValue]] = []

    def guarded(section: FieldSection, values: Mapping[str, StoredValue]) -> dict[str, StoredValue]:
        if secret_specs & set(values) or CLEAR_SECRET in map(str, values.values()):
            raise AssertionError("a step saw a secret")
        seen.append(dict(values))
        return dict(MIGRATIONS[1](section, values))

    adapter = fake_adapter_class(
        provider_code="fake_guarded",
        field_schema=MIGRATED_SCHEMA,
        field_migrations=MappingProxyType({1: guarded, 2: add_has_statement}),
    )
    # The caller hands only ``public_fields`` and the names of the sealed secrets, never their
    # values: nothing is decrypted to migrate.
    result = current_section(
        adapter,
        CREDENTIALS,
        CREDENTIALS_V1,
        stored_version=1,
        secret_names=frozenset(secret_specs),
    )
    assert result == CREDENTIALS_V3
    assert seen == [dict(CREDENTIALS_V1)]


def test_RN_INT_28_declared_only_keeps_declared_non_secret_fields() -> None:
    credentials = {"account_label": "fake-acct", "api_token": CLEAR_SECRET, "account_name": "old"}
    assert declared_only(MIGRATED_ADAPTER, CREDENTIALS, credentials) == {
        "account_label": "fake-acct"
    }
    # Without validating: a value of the wrong type stays, an undeclared field does not.
    configuration = {"max_items": "fake-not-a-number", "statement_label": "fake label"}
    assert declared_only(MIGRATED_ADAPTER, CONFIGURATION, configuration) == {
        "max_items": "fake-not-a-number"
    }
    stored = dict(CONFIGURATION_V1)
    assert declared_only(FakeAdapter, CONFIGURATION, stored) == CONFIGURATION_V1
    assert stored == CONFIGURATION_V1
    assert declared_only(FakeAdapter, FieldSection.BRANCH_LINK, {"location": "fake-loc"}) == {
        "location": "fake-loc"
    }
