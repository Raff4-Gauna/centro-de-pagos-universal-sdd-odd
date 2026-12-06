"""``FieldSpec``, ``FieldType``, ``FieldSection`` and ``FieldIssue`` (SPEC-03, design §3.6)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from decimal import Decimal
from typing import Any

import pytest

from apps.integrations.engine import (
    EngineConfigurationError,
    FieldIssue,
    FieldSection,
    FieldSpec,
    FieldType,
)

# Built at runtime (gitleaks, ruff S105): no source line spells a whole value.
FAKE_VALUE = "fake-secret-" + "token"


def test_AC_ENG_09_field_spec_keeps_declared_attributes() -> None:
    secret = FieldSpec(
        name="access_token",
        type=FieldType.STRING,
        label="Token de acceso",
        secret=True,
        help_text="Lo da el proveedor.",
        pattern=r"TEST-[0-9a-z-]+",
        max_length=256,
    )
    assert (secret.name, secret.type, secret.label) == (
        "access_token",
        FieldType.STRING,
        "Token de acceso",
    )
    assert (secret.required, secret.secret, secret.help_text) == (True, True, "Lo da el proveedor.")
    assert (secret.pattern, secret.max_length) == (r"TEST-[0-9a-z-]+", 256)

    optional = FieldSpec(name="store_name", type=FieldType.STRING, label="Tienda", required=False)
    assert (optional.required, optional.secret, optional.help_text) == (False, False, "")
    assert (optional.pattern, optional.max_length, optional.choices) == (None, None, ())

    choice = FieldSpec(name="mode", type=FieldType.CHOICE, label="Modo", choices=("a", "b"))
    assert choice.choices == ("a", "b")
    integer = FieldSpec(name="n", type=FieldType.INTEGER, label="N", min_value=1, max_value=10)
    assert (integer.min_value, integer.max_value, integer.decimal_places) == (1, 10, None)
    decimal = FieldSpec(
        name="rate",
        type=FieldType.DECIMAL,
        label="Tasa",
        min_value=Decimal("0.5"),
        max_value=Decimal("9.99"),
        decimal_places=2,
    )
    assert (decimal.min_value, decimal.max_value, decimal.decimal_places) == (
        Decimal("0.5"),
        Decimal("9.99"),
        2,
    )
    assert FieldSpec(name="on", type=FieldType.BOOLEAN, label="On").type is FieldType.BOOLEAN

    with pytest.raises(FrozenInstanceError):
        secret.label = "otro"  # type: ignore[misc]
    assert [m.value for m in FieldType] == ["string", "integer", "boolean", "choice", "decimal"]
    assert [m.value for m in FieldSection] == ["credentials", "configuration", "branch_link"]


BASE: dict[str, Any] = {"name": "field_a", "type": FieldType.STRING, "label": "Campo"}


def _decimal(**extra: Any) -> dict[str, Any]:
    return {**BASE, "type": FieldType.DECIMAL, "decimal_places": 2, **extra}


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param({**BASE, "type": FieldType.INTEGER, "secret": True}, id="secret-integer"),
        pytest.param({**BASE, "type": FieldType.BOOLEAN, "secret": True}, id="secret-boolean"),
        pytest.param({**BASE, "pattern": "[unclosed"}, id="pattern-does-not-compile"),
        pytest.param({**BASE, "type": FieldType.INTEGER, "pattern": "x"}, id="pattern-integer"),
        pytest.param({**BASE, "max_length": 0}, id="max-length-zero"),
        pytest.param({**BASE, "max_length": 2049}, id="max-length-over"),
        pytest.param({**BASE, "max_length": True}, id="max-length-bool"),
        pytest.param({**BASE, "type": FieldType.INTEGER, "max_length": 5}, id="max-length-int"),
        pytest.param({**BASE, "type": FieldType.CHOICE}, id="choices-empty"),
        pytest.param({**BASE, "type": FieldType.CHOICE, "choices": ("a", "a")}, id="choices-dup"),
        pytest.param({**BASE, "type": FieldType.CHOICE, "choices": ["a"]}, id="choices-list"),
        pytest.param({**BASE, "type": FieldType.CHOICE, "choices": ("a", "")}, id="choice-blank"),
        pytest.param({**BASE, "choices": ("a",)}, id="choices-on-string"),
        pytest.param(
            {**BASE, "type": FieldType.INTEGER, "min_value": 5, "max_value": 1}, id="int-min-gt-max"
        ),
        pytest.param(
            _decimal(min_value=Decimal("2"), max_value=Decimal("1")), id="decimal-min-gt-max"
        ),
        pytest.param({**BASE, "type": FieldType.INTEGER, "min_value": True}, id="int-bound-bool"),
        pytest.param({**BASE, "min_value": 1}, id="bound-on-string"),
        pytest.param({**BASE, "type": FieldType.DECIMAL}, id="decimal-places-missing"),
        pytest.param(_decimal(decimal_places=7), id="decimal-places-over"),
        pytest.param(_decimal(decimal_places=-1), id="decimal-places-negative"),
        pytest.param({**BASE, "decimal_places": 2}, id="decimal-places-on-string"),
        pytest.param(_decimal(max_value=Decimal("1.234")), id="decimal-bound-too-many-places"),
        pytest.param(_decimal(max_value=Decimal("NaN")), id="decimal-bound-nan"),
        pytest.param({**BASE, "name": "Bad"}, id="name-uppercase"),
        pytest.param({**BASE, "name": "a" * 65}, id="name-too-long"),
        pytest.param({**BASE, "type": "string"}, id="type-not-enum"),
        pytest.param({**BASE, "label": ""}, id="label-empty"),
        pytest.param({**BASE, "label": "x" * 81}, id="label-too-long"),
        pytest.param({**BASE, "help_text": "x" * 301}, id="help-text-too-long"),
        pytest.param({**BASE, "help_text": "a​b"}, id="help-text-control"),
        pytest.param({**BASE, "required": 1}, id="required-not-bool"),
        pytest.param({**BASE, "secret": "yes"}, id="secret-not-bool"),
    ],
)
def test_RF_ENG_06_field_spec_rejects_forbidden_combinations(kwargs: dict[str, Any]) -> None:
    with pytest.raises(EngineConfigurationError) as excinfo:
        FieldSpec(**kwargs)
    message = str(excinfo.value)
    assert message.startswith("field_spec")
    for key in ("pattern", "help_text", "label"):
        value = kwargs.get(key)
        if isinstance(value, str) and value not in {"", "Campo"}:
            assert value not in message


@pytest.mark.parametrize("bound", ["min_value", "max_value"])
def test_RF_ENG_06_decimal_bounds_are_never_float(bound: str) -> None:
    with pytest.raises(EngineConfigurationError, match=bound):
        FieldSpec(**_decimal(**{bound: 1.5}))
    with pytest.raises(EngineConfigurationError, match=bound):
        FieldSpec(**{**BASE, "type": FieldType.INTEGER, bound: 1.0})
    spec = FieldSpec(**_decimal(**{bound: Decimal("1.50")}))
    assert type(getattr(spec, bound)) is Decimal


def test_RF_ENG_06_field_issue_carries_no_value() -> None:
    issue = FieldIssue(section=FieldSection.CREDENTIALS, name="access_token")
    assert [f.name for f in fields(FieldIssue)] == ["section", "name", "code"]
    assert issue.code == "invalid"
    assert FAKE_VALUE not in repr(issue)
    with pytest.raises(TypeError):
        FieldIssue(section=FieldSection.CREDENTIALS, name="access_token", value=FAKE_VALUE)  # type: ignore[call-arg]
    with pytest.raises(FrozenInstanceError):
        issue.name = "other"  # type: ignore[misc]
