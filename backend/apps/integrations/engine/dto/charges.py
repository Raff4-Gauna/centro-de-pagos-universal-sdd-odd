"""Charge DTOs of the engine contract (SPEC-03, design.md §3.5; RF-ENG-03/04/08, RN-ENG-14..16/18).

Every invalid value raises ``ContractValueError`` naming the field, never the value (RN-ENG-08).
No DTO carries the provider's raw body, ``raw`` or ``extra`` fields (RN-ENG-18).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from apps.integrations.engine.capabilities import ChargeMethod
from apps.integrations.engine.dto.refs import ProviderRef
from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.values import (
    require_amount,
    require_currency,
    require_idempotency_key,
    require_text,
    require_utc,
)

_EXTERNAL_REFERENCE = r"[A-Za-z0-9_-]+"


@dataclass(frozen=True, slots=True)
class CreateChargeRequest:
    """Input of ``create_charge``; ``description`` stays out of ``repr`` (RN-ENG-18)."""

    method: ChargeMethod
    amount: Decimal
    currency: str
    external_reference: str
    idempotency_key: str
    expires_in: timedelta
    pos_ref: ProviderRef | None = None
    description: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.method, ChargeMethod):
            raise ContractValueError("method: invalid charge method")
        require_amount(self.amount)
        require_currency(self.currency)
        require_text(self.external_reference, 64, _EXTERNAL_REFERENCE, field="external_reference")
        require_idempotency_key(self.idempotency_key)
        if type(self.expires_in) is not timedelta or self.expires_in <= timedelta(0):
            raise ContractValueError("expires_in: must be a positive timedelta")
        if self.pos_ref is not None and not isinstance(self.pos_ref, ProviderRef):
            raise ContractValueError("pos_ref: must be a ProviderRef")
        if self.description is not None:
            require_text(self.description, 150, field="description")


class ProviderStatus(StrEnum):
    """Normalized charge status reported by the provider (RF-ENG-04)."""

    PENDING = "pending"
    PAID = "paid"
    CANCELED = "canceled"
    EXPIRED = "expired"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"
    FAILED = "failed"
    UNKNOWN = "unknown"


class RefundStatus(StrEnum):
    """Normalized refund status reported by the provider (RF-ENG-08)."""

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class RefundResult:
    """Output of ``refund`` and item of ``ChargeResult.refunds`` (RF-ENG-08, RN-ENG-16)."""

    refund_ref: ProviderRef
    amount: Decimal
    status: RefundStatus

    def __post_init__(self) -> None:
        if not isinstance(self.refund_ref, ProviderRef):
            raise ContractValueError("refund_ref: must be a ProviderRef")
        require_amount(self.amount)
        if not isinstance(self.status, RefundStatus):
            raise ContractValueError("status: invalid refund status")


@dataclass(frozen=True, slots=True)
class ChargeResult:
    """Charge as the provider reports it (RF-ENG-04); ``qr_data`` stays out of ``repr`` (RN-ENG-18).

    ``amount`` and ``currency`` are the provider's, not the requested ones (RN-ENG-14);
    ``expires_at`` is the expiration the provider set, aware in UTC (RN-ENG-15).
    """

    provider_ref: ProviderRef
    external_reference: str
    status: ProviderStatus
    amount: Decimal
    currency: str
    expires_at: datetime | None = None
    refunds: tuple[RefundResult, ...] = ()
    qr_data: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.provider_ref, ProviderRef):
            raise ContractValueError("provider_ref: must be a ProviderRef")
        require_text(self.external_reference, 64, _EXTERNAL_REFERENCE, field="external_reference")
        if not isinstance(self.status, ProviderStatus):
            raise ContractValueError("status: invalid provider status")
        require_amount(self.amount)
        require_currency(self.currency)
        if self.expires_at is not None:
            require_utc(self.expires_at, field="expires_at")
        if type(self.refunds) is not tuple or not all(
            isinstance(refund, RefundResult) for refund in self.refunds
        ):
            raise ContractValueError("refunds: must be a tuple of RefundResult")
        if len({refund.refund_ref for refund in self.refunds}) != len(self.refunds):
            raise ContractValueError("refunds: refund_ref must be unique")
        if self.qr_data is not None:
            require_text(self.qr_data, 4096, field="qr_data")
