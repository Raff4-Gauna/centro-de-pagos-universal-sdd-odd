"""Money, currency, text and idempotency-key invariants (SPEC-03, design.md §3.5). Pure."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from uuid import uuid4

import pytest

from apps.integrations.engine import (
    ChargeResult,
    ContractValueError,
    ProviderRef,
    ProviderStatus,
    RefundResult,
    RefundStatus,
    provider_amount,
    require_amount,
    require_currency,
    require_idempotency_key,
    require_text,
    require_utc,
)

BAD_AMOUNTS = ("1500.5", "1500.001", "0.00", "-1.00", "12345678901.23", "1500", "NaN")


@pytest.mark.parametrize("value", [*map(Decimal, BAD_AMOUNTS), 1500.0, 1500, "1500.00"])
def test_AC_ENG_17_require_amount_rejects_without_rounding(value: object) -> None:
    with pytest.raises(ContractValueError, match=r"^amount: invalid amount$"):
        require_amount(value)


@pytest.mark.parametrize("raw", ["1500.00", "0.01", "1234567890.12"])
def test_AC_ENG_17_require_amount_keeps_exact_value(raw: str) -> None:
    value = Decimal(raw)
    result = require_amount(value)
    assert result is value
    assert str(result) == raw


def _charge_result(amount: Decimal) -> ChargeResult:
    return ChargeResult(ProviderRef("fake-ref-1"), "chg_01", ProviderStatus.PAID, amount, "ARS")


def _refund_result(amount: Decimal) -> RefundResult:
    return RefundResult(ProviderRef("fake-refund-1"), amount, RefundStatus.SUCCEEDED)


RESULT_BUILDERS = [_charge_result, _refund_result]


@pytest.mark.parametrize("build", RESULT_BUILDERS)
def test_AC_ENG_17_charge_and_refund_results_reject_bad_amounts(
    build: Callable[[Decimal], object],
) -> None:
    for raw in ("1500.5", "1500.001", "0.00", "-1.00", "12345678901.23"):
        with pytest.raises(ContractValueError, match=r"^amount: invalid amount$"):
            build(Decimal(raw))
    exact = Decimal("1500.00")
    built = build(exact)
    assert built.amount is exact  # type: ignore[attr-defined]
    assert str(built.amount) == "1500.00"  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1500.5", "1500.50"), ("1500", "1500.00"), ("1500.500", "1500.50"), ("0.01", "0.01")],
)
def test_AC_ENG_33_provider_amount_converts_only_without_change(raw: str, expected: str) -> None:
    assert str(provider_amount(Decimal(raw))) == expected


@pytest.mark.parametrize("value", [*map(Decimal, ("1500.001", "0.00", "-5", "1E+11", "1E+30")), 1])
def test_AC_ENG_33_provider_amount_rejects_changes_and_out_of_range(value: object) -> None:
    with pytest.raises(ContractValueError):
        provider_amount(value)


def test_RN_ENG_14_require_currency_has_iso_4217_shape() -> None:
    assert require_currency("ARS") == "ARS"
    for value in ("ars", "AR", "ARSS", " ARS", None):
        with pytest.raises(ContractValueError, match=r"^currency: invalid currency$"):
            require_currency(value)


def test_RN_ENG_06_idempotency_key_is_lowercase_uuid() -> None:
    key = str(uuid4())
    assert require_idempotency_key(key) == key
    for value in (key.upper(), key.replace("-", ""), key + "0", f"{{{key}}}", uuid4(), ""):
        with pytest.raises(ContractValueError, match="idempotency_key: must be a lowercase UUID"):
            require_idempotency_key(value)


def test_RF_ENG_03_require_text_rejects_empty_long_control_and_mismatch() -> None:
    assert require_text("ref-1", 64, r"[a-z0-9-]+") == "ref-1"
    bad = ("", "abcdef", "a\nb", "a\x7fb", "a\u202eb", "a\u200bb", "a\u2028b", "a\u2029b", 5)
    for value in bad:
        with pytest.raises(ContractValueError, match=r"^text: invalid text$"):
            require_text(value, 5)
    with pytest.raises(ContractValueError):
        require_text("ref 1", 64, r"[a-z0-9-]+")


PROBE_TEXT = "fake-secret-0123456789"
PROBE_AMOUNT = Decimal("987654.321")
Validator = Callable[[object], object]
LEAKS: list[tuple[Validator, object]] = [
    (require_amount, PROBE_AMOUNT),
    (provider_amount, PROBE_AMOUNT),
    (require_currency, PROBE_TEXT),
    (require_utc, PROBE_TEXT),
    (require_idempotency_key, PROBE_TEXT),
    (lambda value: require_text(value, 5), PROBE_TEXT),
]


@pytest.mark.parametrize(("fn", "value"), LEAKS)
def test_RN_ENG_08_contract_value_error_never_contains_value(fn: Validator, value: object) -> None:
    with pytest.raises(ContractValueError) as caught:
        fn(value)
    for rendered in (str(caught.value), repr(caught.value), repr(caught.value.args)):
        assert str(value) not in rendered
    assert caught.value.__cause__ is None
