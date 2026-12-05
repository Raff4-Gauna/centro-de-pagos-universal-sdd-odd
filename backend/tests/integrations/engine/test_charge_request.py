"""``ProviderRef`` and ``CreateChargeRequest`` (SPEC-03, design.md §3.5). Pure, no network."""

from __future__ import annotations

import uuid
from dataclasses import FrozenInstanceError
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest

from apps.integrations.engine import (
    ChargeMethod,
    ContractValueError,
    CreateChargeRequest,
    ProviderRef,
)

# Synthetic idempotency key built at runtime, so no UUID literal reaches the secret scanner.
IDEMPOTENCY = str(uuid.UUID(int=0x0F8FAD5B))
DESCRIPTION = "fake-secret-description"


def make(**overrides: Any) -> CreateChargeRequest:
    fields: dict[str, Any] = {
        "method": ChargeMethod.QR,
        "amount": Decimal("1500.00"),
        "currency": "ARS",
        "external_reference": "chg_01-A",
        "idempotency_key": IDEMPOTENCY,
        "expires_in": timedelta(minutes=30),
        "pos_ref": ProviderRef("pos-1"),
        "description": DESCRIPTION,
    }
    return CreateChargeRequest(**(fields | overrides))


def test_RF_ENG_03_create_charge_request_is_frozen_with_optional_fields() -> None:
    request = make(pos_ref=None, description=None)
    assert request.pos_ref is None
    assert request.description is None
    with pytest.raises(FrozenInstanceError):
        request.amount = Decimal("1.00")  # type: ignore[misc]


@pytest.mark.parametrize(
    "amount", [*map(Decimal, ("1500.5", "1500.001", "0.00", "-1.00", "12345678901.23")), "1500.00"]
)
def test_AC_ENG_17_create_charge_request_rejects_bad_amounts(amount: object) -> None:
    with pytest.raises(ContractValueError, match=r"^amount: invalid amount$"):
        make(amount=amount)


def test_AC_ENG_07_decimal_passes_exact_and_float_is_rejected() -> None:
    amount = Decimal("1500.00")
    request = make(amount=amount)
    assert request.amount is amount
    assert str(request.amount) == "1500.00"
    for value in (1500.0, 1500):
        with pytest.raises(ContractValueError, match=r"^amount: invalid amount$"):
            make(amount=value)


@pytest.mark.parametrize("value", ["", "a" * 65, "chg 01", "chg.01", None])
def test_AC_ENG_34_external_reference_rejected(value: object) -> None:
    with pytest.raises(ContractValueError, match=r"^external_reference: invalid text$"):
        make(external_reference=value)
    assert make(external_reference="a" * 64).external_reference == "a" * 64


@pytest.mark.parametrize(
    "value", ["a" * 151, "", "pago\n1", "pago\u202e1", "pago\u200b1", "pago\u20281", 5]
)
def test_AC_ENG_34_description_over_150_or_with_control_rejected(value: object) -> None:
    with pytest.raises(ContractValueError, match=r"^description: invalid text$"):
        make(description=value)
    assert make(description="ñ" * 150).description == "ñ" * 150


@pytest.mark.parametrize("value", [timedelta(0), timedelta(seconds=-1), 1800, None])
def test_RN_ENG_15_expires_in_must_be_positive(value: object) -> None:
    with pytest.raises(ContractValueError, match=r"^expires_in: must be a positive timedelta$"):
        make(expires_in=value)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("method", "qr", r"^method: invalid charge method$"),
        ("currency", "ars", r"^currency: invalid currency$"),
        ("idempotency_key", IDEMPOTENCY.upper(), r"^idempotency_key: must be a lowercase UUID$"),
        ("pos_ref", "pos-1", r"^pos_ref: must be a ProviderRef$"),
    ],
)
def test_RF_ENG_03_create_charge_request_rejects_other_fields(
    field: str, value: object, message: str
) -> None:
    with pytest.raises(ContractValueError, match=message):
        make(**{field: value})


def test_RN_ENG_18_description_not_in_repr() -> None:
    request = make()
    assert DESCRIPTION not in repr(request)
    assert "description" not in repr(request)
    with pytest.raises(ContractValueError) as caught:
        make(description=DESCRIPTION + "\n")
    assert DESCRIPTION not in str(caught.value)


def test_RN_ENG_12_provider_ref_fits_128_without_spaces() -> None:
    ref = ProviderRef("S" * 128)
    assert str(ref) == ref.value == "S" * 128
    for value in ("", "S" * 129, "pos 1", "pos\t1", "pos\u00a01", "pos\u200b1", 7):
        with pytest.raises(ContractValueError, match=r"^provider_ref: invalid text$"):
            ProviderRef(value)  # type: ignore[arg-type]
