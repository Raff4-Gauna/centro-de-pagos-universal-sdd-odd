"""Webhook notice: no status (RN-ENG-17), no raw body (RN-ENG-18); design §3.5, RF-ENG-09."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from apps.integrations.engine.dto.refs import ProviderRef
from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.values import require_text, require_utc


class EventKind(StrEnum):
    """What the notice is about (RF-ENG-09)."""

    CHARGE = "charge"
    REFUND = "refund"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class ProviderEvent:
    """Output of ``parse_webhook``; ``dedup_key`` is stable for the same resent notice."""

    dedup_key: str
    kind: EventKind
    provider_ref: ProviderRef | None
    account_id: str | None
    occurred_at: datetime

    def __post_init__(self) -> None:
        require_text(self.dedup_key, 255, field="dedup_key")
        if not isinstance(self.kind, EventKind):
            raise ContractValueError("kind: invalid event kind")
        optional = self.provider_ref is None and self.kind is EventKind.OTHER
        if not optional and not isinstance(self.provider_ref, ProviderRef):
            raise ContractValueError("provider_ref: must be a ProviderRef")
        if self.account_id is not None:
            require_text(self.account_id, 128, r"\S+", field="account_id")
        require_utc(self.occurred_at, field="occurred_at")
