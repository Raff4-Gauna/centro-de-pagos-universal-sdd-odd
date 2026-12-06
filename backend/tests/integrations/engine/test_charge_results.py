"""``ChargeResult``, ``RefundResult`` and their statuses (SPEC-03, design.md §3.5). Pure."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from apps.integrations.engine import (
    ChargeResult,
    ContractValueError,
    ProviderRef,
    ProviderStatus,
    RefundResult,
    RefundStatus,
)

MARKER = "fake-provider-marker-1"
EXPIRES = datetime(2026, 12, 6, 15, 30, tzinfo=UTC)


def refund(ref: str = "fake-refund-1", **overrides: Any) -> RefundResult:
    values: dict[str, Any] = {
        "refund_ref": ProviderRef(ref),
        "amount": Decimal("100.00"),
        "status": RefundStatus.SUCCEEDED,
    }
    return RefundResult(**(values | overrides))


def make(**overrides: Any) -> ChargeResult:
    values: dict[str, Any] = {
        "provider_ref": ProviderRef("fake-ref-1"),
        "external_reference": "chg_01-A",
        "status": ProviderStatus.PENDING,
        "amount": Decimal("1500.00"),
        "currency": "ARS",
    }
    return ChargeResult(**(values | overrides))


def test_RF_ENG_04_charge_result_fields_and_defaults() -> None:
    result = make()
    assert [f.name for f in fields(ChargeResult)] == [
        "provider_ref",
        "external_reference",
        "status",
        "amount",
        "currency",
        "expires_at",
        "refunds",
        "qr_data",
    ]
    assert (result.expires_at, result.refunds, result.qr_data) == (None, (), None)
    full = make(expires_at=EXPIRES, refunds=(refund(),), qr_data="fake-qr-data")
    assert full.expires_at == EXPIRES
    assert full.refunds == (refund(),)
    assert {s.value for s in ProviderStatus} == {
        "pending",
        "paid",
        "canceled",
        "expired",
        "refunded",
        "partially_refunded",
        "failed",
        "unknown",
    }
    with pytest.raises(FrozenInstanceError):
        result.amount = Decimal("1.00")  # type: ignore[misc]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"provider_ref": "fake-ref-1"}, "provider_ref: must be a ProviderRef"),
        ({"external_reference": "chg 01"}, "external_reference: invalid text"),
        ({"status": "paid"}, "status: invalid provider status"),
        ({"currency": "ars"}, "currency: invalid currency"),
        ({"refunds": [refund()]}, "refunds: must be a tuple of RefundResult"),
        ({"refunds": ("fake-refund-1",)}, "refunds: must be a tuple of RefundResult"),
        ({"qr_data": ""}, "qr_data: invalid text"),
        ({"qr_data": "q" * 4097}, "qr_data: invalid text"),
        ({"qr_data": "a\u202eb"}, "qr_data: invalid text"),
    ],
)
def test_RF_ENG_04_charge_result_rejects_invalid_fields(
    overrides: dict[str, Any], message: str
) -> None:
    with pytest.raises(ContractValueError, match=f"^{message}$"):
        make(**overrides)
    assert make(qr_data="q" * 4096).qr_data == "q" * 4096


@pytest.mark.parametrize(
    "value",
    [
        datetime(2026, 12, 6, 15, 30),  # noqa: DTZ001 - the naive datetime is the case under test
        datetime(2026, 12, 6, 15, 30, tzinfo=timezone(timedelta(hours=-3))),
        "2026-12-06T15:30:00Z",
    ],
)
def test_AC_ENG_19_charge_result_rejects_naive_expires_at(value: object) -> None:
    with pytest.raises(ContractValueError, match=r"^expires_at: must be an aware datetime in UTC$"):
        make(expires_at=value)
    assert make(expires_at=EXPIRES).expires_at is EXPIRES


def test_RN_ENG_16_refund_refs_are_unique() -> None:
    first, second = refund("fake-refund-1"), refund("fake-refund-2")
    assert make(refunds=(first, second)).refunds == (first, second)
    duplicate = refund("fake-refund-1", amount=Decimal("50.00"))
    with pytest.raises(ContractValueError, match=r"^refunds: refund_ref must be unique$"):
        make(refunds=(first, second, duplicate))


def test_RF_ENG_08_refund_status_values() -> None:
    assert [s.name for s in RefundStatus] == ["PENDING", "SUCCEEDED", "FAILED", "UNKNOWN"]
    assert {s.value for s in RefundStatus} == {"pending", "succeeded", "failed", "unknown"}
    for status in RefundStatus:
        assert refund(status=status).status is status
    with pytest.raises(ContractValueError, match=r"^status: invalid refund status$"):
        refund(status="succeeded")
    with pytest.raises(ContractValueError, match=r"^refund_ref: must be a ProviderRef$"):
        refund(refund_ref="fake-refund-1")
    with pytest.raises(FrozenInstanceError):
        refund().status = RefundStatus.FAILED  # type: ignore[misc]


def test_AC_ENG_23_results_have_no_raw_fields() -> None:
    charge = make(qr_data=MARKER, refunds=(refund(),))
    for result in (charge, refund()):
        names = {f.name for f in fields(result)}
        assert not names & {"raw", "extra", "body", "payload", "response", "data"}
        assert not hasattr(result, "__dict__")  # slots: no ad-hoc attribute can carry the body
        with pytest.raises((AttributeError, TypeError)):
            object.__setattr__(result, "raw", MARKER)
    assert MARKER not in repr(charge)


def test_RN_ENG_08_result_errors_never_contain_the_value() -> None:
    probe = "fake-secret-0123456789"
    for overrides in ({"currency": probe}, {"qr_data": probe + "\n"}, {"expires_at": probe}):
        with pytest.raises(ContractValueError) as caught:
            make(**overrides)
        assert probe not in str(caught.value)
        assert probe not in repr(caught.value.args)
