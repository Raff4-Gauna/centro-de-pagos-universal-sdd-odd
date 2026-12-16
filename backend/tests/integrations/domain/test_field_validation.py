"""Field validation (``domain/field_validation.py``): AC-INT-05 (domain), RN-INT-07, design.md §7.

Pure: no database. The schemas are built with the engine's ``FieldSpec`` (SPEC-03 design.md §3.6),
the same an adapter declares; the values are synthetic (``fake-secret-…``, C-06).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

import pytest

from apps.integrations.domain.field_validation import (
    FIELD_MESSAGES,
    MAX_SECTION_BYTES,
    MAX_SECTION_FIELDS,
    MAX_TEXT_LENGTH,
    FieldError,
    FieldErrorCode,
    sections_too_large,
    validate_section,
)
from apps.integrations.engine import FieldSpec, FieldType

SECRET_VALUE = "fake-secret-value-for-tests"  # noqa: S105 - synthetic, not a credential

TOKEN = FieldSpec(name="api_token", type=FieldType.STRING, label="Token", secret=True)
MERCHANT = FieldSpec(
    name="merchant_code", type=FieldType.STRING, label="Comercio", pattern=r"[A-Z]{3}-[0-9]{4}"
)
# What AC-INT-05 has the FakeAdapter declare: a required secret and a non-secret with a format.
FAKE_CREDENTIALS = (TOKEN, MERCHANT)

SHORT = FieldSpec(name="alias", type=FieldType.STRING, label="Alias", max_length=5)
FREE = FieldSpec(name="note", type=FieldType.STRING, label="Nota", required=False)
COUNT = FieldSpec(
    name="retries", type=FieldType.INTEGER, label="Reintentos", min_value=1, max_value=5
)
FLAG = FieldSpec(name="sandbox", type=FieldType.BOOLEAN, label="Sandbox", required=False)
MODE = FieldSpec(name="mode", type=FieldType.CHOICE, label="Modo", choices=("auto", "manual"))
RATE = FieldSpec(
    name="rate",
    type=FieldType.DECIMAL,
    label="Tasa",
    decimal_places=2,
    min_value=Decimal("0.50"),
    max_value=Decimal("10.00"),
)
GREEDY = FieldSpec(name="greedy", type=FieldType.STRING, label="Greedy", pattern=r"(a+)+b")


def codes(errors: tuple[FieldError, ...]) -> list[tuple[str | None, FieldErrorCode]]:
    return [(error.name, error.code) for error in errors]


def test_AC_INT_05_missing_required_secret_names_field() -> None:
    result = validate_section(FAKE_CREDENTIALS, {"merchant_code": "ABC-1234"})

    assert codes(result.errors) == [("api_token", FieldErrorCode.REQUIRED)]
    assert not result.ok


@pytest.mark.parametrize("empty", [None, ""])
def test_AC_INT_05_empty_required_value_is_missing(empty: object) -> None:
    result = validate_section(FAKE_CREDENTIALS, {"api_token": empty, "merchant_code": "ABC-1234"})

    assert codes(result.errors) == [("api_token", FieldErrorCode.REQUIRED)]


def test_AC_INT_05_bad_format_names_field() -> None:
    result = validate_section(FAKE_CREDENTIALS, {"api_token": SECRET_VALUE, "merchant_code": "abc"})

    assert codes(result.errors) == [("merchant_code", FieldErrorCode.INVALID)]


def test_AC_INT_05_both_fields_valid_pass() -> None:
    values = {"api_token": SECRET_VALUE, "merchant_code": "ABC-1234"}

    result = validate_section(FAKE_CREDENTIALS, values)

    assert result.ok
    assert result.errors == ()
    assert result.values == values


def test_AC_INT_05_errors_follow_the_declared_order_then_unknown_keys() -> None:
    result = validate_section(FAKE_CREDENTIALS, {"merchant_code": "abc", "zeta": 1, "beta": 2})

    assert codes(result.errors) == [
        ("api_token", FieldErrorCode.REQUIRED),
        ("merchant_code", FieldErrorCode.INVALID),
        ("beta", FieldErrorCode.UNKNOWN_FIELD),
        ("zeta", FieldErrorCode.UNKNOWN_FIELD),
    ]


def test_RN_INT_07_optional_field_may_be_absent() -> None:
    result = validate_section((FREE, FLAG), {})

    assert result.ok
    assert result.values == {}


BAD_VALUES = [
    (FAKE_CREDENTIALS, {"api_token": SECRET_VALUE, "merchant_code": SECRET_VALUE}),
    ((SHORT,), {"alias": SECRET_VALUE}),
    ((MODE,), {"mode": SECRET_VALUE}),
    ((COUNT,), {"retries": SECRET_VALUE}),
    ((RATE,), {"rate": SECRET_VALUE}),
    ((FLAG,), {"sandbox": SECRET_VALUE}),
    ((TOKEN,), {"api_token": SECRET_VALUE * 200}),
    ((TOKEN,), {"api_token": SECRET_VALUE, SECRET_VALUE: SECRET_VALUE}),
    ((TOKEN,), {"api_token": [SECRET_VALUE]}),
    ((TOKEN,), {"api_token": SECRET_VALUE * 1000}),
]


@pytest.mark.parametrize(("specs", "values"), BAD_VALUES)
def test_RN_INT_07_messages_never_contain_value(
    specs: tuple[FieldSpec, ...], values: dict[str, object]
) -> None:
    result = validate_section(specs, values)

    assert result.errors
    for error in result.errors:
        assert error.message == FIELD_MESSAGES[error.code]
        assert SECRET_VALUE not in error.message
        assert SECRET_VALUE not in str(error)
        assert SECRET_VALUE not in repr(error)
    assert SECRET_VALUE not in repr(result)


def test_RN_INT_07_valid_values_stay_out_of_repr() -> None:
    result = validate_section((TOKEN,), {"api_token": SECRET_VALUE})

    assert result.ok
    assert SECRET_VALUE not in repr(result)


def test_RN_INT_07_messages_are_fixed_per_code() -> None:
    assert set(FIELD_MESSAGES) == set(FieldErrorCode)
    assert all(message and "{" not in message for message in FIELD_MESSAGES.values())


INVALID = FieldErrorCode.INVALID
OK = None
LIMITS: list[tuple[str, tuple[FieldSpec, ...], dict[str, object], FieldErrorCode | None]] = [
    # string: max_length of the schema, and never more than 2048 (design §7)
    ("max_length_at_limit", (SHORT,), {"alias": "abcde"}, OK),
    ("max_length_over", (SHORT,), {"alias": "abcdef"}, INVALID),
    ("cap_2048_at_limit", (TOKEN,), {"api_token": "x" * MAX_TEXT_LENGTH}, OK),
    ("cap_2048_over", (TOKEN,), {"api_token": "x" * (MAX_TEXT_LENGTH + 1)}, INVALID),
    ("string_not_text", (TOKEN,), {"api_token": 12}, INVALID),
    # pattern with fullmatch, not search
    ("pattern_fullmatch", (MERCHANT,), {"merchant_code": "ABC-1234"}, OK),
    ("pattern_prefix_only", (MERCHANT,), {"merchant_code": "ABC-12345"}, INVALID),
    ("pattern_suffix_only", (MERCHANT,), {"merchant_code": "xABC-1234"}, INVALID),
    # choices
    ("choice_in", (MODE,), {"mode": "auto"}, OK),
    ("choice_out", (MODE,), {"mode": "AUTO"}, INVALID),
    ("choice_not_text", (MODE,), {"mode": 1}, INVALID),
    # boolean
    ("boolean_true", (FLAG,), {"sandbox": True}, OK),
    ("boolean_text", (FLAG,), {"sandbox": "true"}, INVALID),
    ("boolean_int", (FLAG,), {"sandbox": 1}, INVALID),
    # integer with min_value/max_value
    ("integer_min", (COUNT,), {"retries": 1}, OK),
    ("integer_max", (COUNT,), {"retries": 5}, OK),
    ("integer_below_min", (COUNT,), {"retries": 0}, INVALID),
    ("integer_above_max", (COUNT,), {"retries": 6}, INVALID),
    ("integer_bool", (COUNT,), {"retries": True}, INVALID),
    ("integer_float", (COUNT,), {"retries": 2.0}, INVALID),
    ("integer_text", (COUNT,), {"retries": "2"}, INVALID),
    # decimal with decimal_places and min_value/max_value; never float
    ("decimal_text", (RATE,), {"rate": "1.25"}, OK),
    ("decimal_object", (RATE,), {"rate": Decimal("1.25")}, OK),
    ("decimal_int", (RATE,), {"rate": 2}, OK),
    ("decimal_min", (RATE,), {"rate": "0.50"}, OK),
    ("decimal_max", (RATE,), {"rate": "10"}, OK),
    ("decimal_below_min", (RATE,), {"rate": "0.49"}, INVALID),
    ("decimal_above_max", (RATE,), {"rate": "10.01"}, INVALID),
    ("decimal_places_over", (RATE,), {"rate": "1.255"}, INVALID),
    ("decimal_object_places_over", (RATE,), {"rate": Decimal("1.255")}, INVALID),
    ("decimal_float", (RATE,), {"rate": 1.25}, INVALID),
    ("decimal_bool", (RATE,), {"rate": True}, INVALID),
    ("decimal_exponent", (RATE,), {"rate": "1E+0"}, INVALID),
    ("decimal_nan", (RATE,), {"rate": "NaN"}, INVALID),
    ("decimal_nan_object", (RATE,), {"rate": Decimal("NaN")}, INVALID),
    ("decimal_infinity", (RATE,), {"rate": "Infinity"}, INVALID),
    ("decimal_spaces", (RATE,), {"rate": " 1.25"}, INVALID),
    ("decimal_empty_fraction", (RATE,), {"rate": "1."}, INVALID),
    ("decimal_negative", (RATE,), {"rate": "-1.00"}, INVALID),
]


@pytest.mark.parametrize(
    ("specs", "values", "expected"),
    [case[1:] for case in LIMITS],
    ids=[case[0] for case in LIMITS],
)
def test_RN_INT_07_limits(
    specs: tuple[FieldSpec, ...], values: dict[str, object], expected: FieldErrorCode | None
) -> None:
    result = validate_section(specs, values)

    if expected is None:
        assert result.errors == ()
    else:
        assert codes(result.errors) == [(next(iter(values)), expected)]


def test_RN_INT_07_decimal_is_read_as_decimal() -> None:
    result = validate_section((RATE,), {"rate": "1.25"})

    assert result.values["rate"] == Decimal("1.25")
    assert type(result.values["rate"]) is Decimal

    from_int = validate_section((RATE,), {"rate": 2})
    assert type(from_int.values["rate"]) is Decimal


def test_RN_INT_07_pattern_runs_after_the_length_cut() -> None:
    """A text over the cut is rejected by its length: the adapter's pattern never sees it."""
    capped = FieldSpec(
        name="greedy", type=FieldType.STRING, label="Greedy", pattern=r"(a+)+b", max_length=10
    )

    result = validate_section((capped,), {"greedy": "a" * 4000})

    assert codes(result.errors) == [("greedy", FieldErrorCode.INVALID)]


def test_RN_INT_07_unknown_field() -> None:
    result = validate_section((TOKEN,), {"api_token": SECRET_VALUE, "organization_id": "x"})

    assert codes(result.errors) == [("organization_id", FieldErrorCode.UNKNOWN_FIELD)]
    assert "organization_id" not in result.values


def test_RN_INT_07_at_most_32_fields_per_section() -> None:
    at_limit = {f"key_{index}": "x" for index in range(MAX_SECTION_FIELDS)}
    over = {f"key_{index}": "x" for index in range(MAX_SECTION_FIELDS + 1)}

    assert all(error.code is FieldErrorCode.UNKNOWN_FIELD for error in _errors(at_limit))
    assert codes(_errors(over)) == [(None, FieldErrorCode.TOO_LARGE)]


def _errors(values: Mapping[str, object]) -> tuple[FieldError, ...]:
    return validate_section((), values).errors


def test_RN_INT_07_section_over_16_kib_is_too_large() -> None:
    result = validate_section((TOKEN,), {"api_token": "x" * (MAX_SECTION_BYTES + 1)})

    assert codes(result.errors) == [(None, FieldErrorCode.TOO_LARGE)]
    assert result.values == {}


def test_RN_INT_07_total_over_16_kib_is_too_large() -> None:
    half = "x" * (MAX_SECTION_BYTES // 2)

    assert not sections_too_large({"a": "x"}, {"b": "y"})
    assert sections_too_large({"a": half}, {"b": half})
    assert MAX_SECTION_BYTES == 16 * 1024


@pytest.mark.parametrize("values", [None, ["api_token"], "api_token"])
def test_RN_INT_07_section_must_be_an_object(values: object) -> None:
    result = validate_section((TOKEN,), values)

    assert codes(result.errors) == [(None, FieldErrorCode.INVALID)]


@pytest.mark.parametrize("key", [7, "Api-Token", SECRET_VALUE, "x" * 65])
def test_RN_INT_07_key_that_cannot_be_a_field_name_is_not_echoed(key: object) -> None:
    """Such a key could be anything the client typed: it is reported on the section, unnamed."""
    result = validate_section((TOKEN,), {"api_token": "ok", key: "x", "other_key": "y"})

    assert codes(result.errors) == [
        ("other_key", FieldErrorCode.UNKNOWN_FIELD),
        (None, FieldErrorCode.UNKNOWN_FIELD),
    ]


# --- What PostgreSQL's jsonb cannot keep: U+0000 and a text that is not valid UTF-8 ---


@pytest.mark.parametrize("bad", ["\x00", "\ud800"], ids=["nul", "surrogate"])
def test_RN_INT_07_text_that_cannot_be_stored_is_invalid(bad: str) -> None:
    required = FieldSpec(name="code", type=FieldType.STRING, label="Código", pattern=r"[^x]*")
    for text in (bad, f"a{bad}", f"{bad}b"):
        result = validate_section((FREE, required), {"note": text, "code": text})
        assert codes(result.errors) == [
            ("note", FieldErrorCode.INVALID),
            ("code", FieldErrorCode.INVALID),
        ]
        assert result.values == {}


def test_RN_INT_07_unstorable_keys_and_nested_values_are_refused_not_raised() -> None:
    result = validate_section((FREE,), {"\ud800": "x", "\x00": "y", "note": ["\ud800"]})

    assert codes(result.errors) == [
        ("note", FieldErrorCode.INVALID),
        (None, FieldErrorCode.UNKNOWN_FIELD),
    ]


@pytest.mark.parametrize(
    "text", ["\x01", "\x1f\x7f", "a\tb\nc", "\u200b", "\u2028", "\U0001f468\u200d\U0001f373", " "]
)
def test_RN_INT_07_other_characters_are_still_accepted(text: str) -> None:
    """Only what cannot be stored is refused: no rule about control characters (De #241)."""
    assert validate_section((FREE,), {"note": text}).values == {"note": text}
