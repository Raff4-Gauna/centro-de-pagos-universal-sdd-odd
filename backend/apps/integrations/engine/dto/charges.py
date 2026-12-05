"""Charge DTOs of the engine contract (SPEC-03, design.md §3.5; RF-ENG-03, RN-ENG-14/15).

Every invalid value raises ``ContractValueError`` naming the field, never the value (RN-ENG-08).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

from apps.integrations.engine.capabilities import ChargeMethod
from apps.integrations.engine.dto.refs import ProviderRef
from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.values import (
    require_amount,
    require_currency,
    require_idempotency_key,
    require_text,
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
