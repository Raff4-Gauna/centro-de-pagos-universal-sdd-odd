"""``FieldSchema``: sections, order and construction invariants (SPEC-03, design §3.6; Q-329)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from typing import Any

import pytest

from apps.integrations.engine import (
    EngineConfigurationError,
    FieldSchema,
    FieldSection,
    FieldSpec,
    FieldType,
)

SECTIONS = [section.value for section in FieldSection]


def _only(section: str, specs: object) -> dict[str, Any]:
    """One section as keyword arguments; with ``Any``, mypy accepts that it is not ``version``."""
    return {section: specs}


def _field(name: str, **extra: Any) -> FieldSpec:
    return FieldSpec(**{"name": name, "type": FieldType.STRING, "label": "Campo", **extra})


def _many(count: int) -> tuple[FieldSpec, ...]:
    return tuple(_field(f"field_{index}") for index in range(count))


def test_AC_ENG_09_schema_keeps_sections_and_order() -> None:
    token = _field("access_token", secret=True, help_text="Lo da el proveedor.")
    alias = _field("account_alias", required=False, pattern=r"[a-z]+")
    expiry = _field("expiry_minutes", type=FieldType.INTEGER, min_value=1)
    city = _field("city")
    address = _field("address")

    # Not in alphabetical order: the schema keeps the declared one.
    schema = FieldSchema(
        credentials=(token, alias), configuration=(expiry,), branch_link=(city, address)
    )
    assert schema.credentials == (token, alias)
    assert schema.credentials[0] is token
    assert schema.configuration == (expiry,)
    assert schema.branch_link == (city, address)

    assert [f.name for f in fields(FieldSchema)] == [*SECTIONS, "version"]
    empty = FieldSchema()
    assert (empty.credentials, empty.configuration, empty.branch_link) == ((), (), ())
    with pytest.raises(FrozenInstanceError):
        schema.credentials = ()  # type: ignore[misc]


def test_RF_ENG_06_schema_rejects_duplicates_over_32_and_secret_outside_credentials() -> None:
    for section in SECTIONS:
        prefix = rf"^field_schema\.{section}"
        duplicated = (_field("city"), _field("zone"), _field("city", label="Otra"))
        with pytest.raises(EngineConfigurationError, match=rf"{prefix}\[city\]: .*repeat") as exc:
            FieldSchema(**_only(section, duplicated))
        assert "Otra" not in str(exc.value)

        assert len(getattr(FieldSchema(**_only(section, _many(32))), section)) == 32
        with pytest.raises(EngineConfigurationError, match=rf"{prefix}: .*32"):
            FieldSchema(**_only(section, _many(33)))

        wrong_values: list[Any] = [[_field("city")], (_field("city"), "opaque"), None]
        for wrong in wrong_values:
            with pytest.raises(EngineConfigurationError, match=rf"{prefix}: .*tuple") as exc:
                FieldSchema(**_only(section, wrong))
            assert "opaque" not in str(exc.value)

    secret = _field("access_token", secret=True)
    assert FieldSchema(credentials=(secret,)).credentials == (secret,)
    for section in ("configuration", "branch_link"):
        with pytest.raises(
            EngineConfigurationError, match=rf"^field_schema\.{section}\[access_token\]: .*secret"
        ):
            FieldSchema(**_only(section, (_field("city"), secret)))

    # Names are unique per section, not across the schema.
    shared = (_field("city"),)
    schema = FieldSchema(credentials=shared, configuration=shared, branch_link=shared)
    assert schema.credentials == schema.configuration == schema.branch_link == shared


def test_RF_ENG_06_credentials_section_only_admits_string_and_choice() -> None:
    allowed = (_field("alias"), _field("mode", type=FieldType.CHOICE, choices=("a", "b")))
    assert FieldSchema(credentials=allowed).credentials == allowed

    rejected = (
        _field("count", type=FieldType.INTEGER),
        _field("enabled", type=FieldType.BOOLEAN),
        _field("rate", type=FieldType.DECIMAL, decimal_places=2),
    )
    for spec in rejected:
        with pytest.raises(
            EngineConfigurationError,
            match=rf"^field_schema\.credentials\[{spec.name}\]: .*string and choice",
        ):
            FieldSchema(credentials=(*allowed, spec))
    assert FieldSchema(configuration=rejected).configuration == rejected
    assert FieldSchema(branch_link=rejected).branch_link == rejected
