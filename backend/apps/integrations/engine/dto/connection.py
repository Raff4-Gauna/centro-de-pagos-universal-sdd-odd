"""``test_connection`` result: no credentials, no raw body (design §3.5; RF-ENG-07, RN-ENG-18)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from apps.integrations.engine.errors import ContractValueError, ErrorReason
from apps.integrations.engine.values import require_text


class ConnectionResult(StrEnum):
    """Normalized outcome of ``test_connection`` (RF-ENG-07)."""

    CONNECTED = "connected"
    AUTH_INVALID = "auth_invalid"
    UNREACHABLE = "unreachable"


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    """``CONNECTED`` iff ``account_id`` and no ``reason``; else ``reason`` and no ``account_id``."""

    result: ConnectionResult
    account_id: str | None = None
    reason: ErrorReason | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.result, ConnectionResult):
            raise ContractValueError("result: invalid connection result")
        if self.reason is not None and not isinstance(self.reason, ErrorReason):
            raise ContractValueError("reason: invalid error reason")
        if self.result is ConnectionResult.CONNECTED:
            require_text(self.account_id, 128, r"\S+", field="account_id")
            if self.reason is not None:
                raise ContractValueError("reason: must be empty when connected")
            return
        if self.reason is None:
            raise ContractValueError("reason: required when not connected")
        if self.account_id is not None:
            raise ContractValueError("account_id: must be empty when not connected")
