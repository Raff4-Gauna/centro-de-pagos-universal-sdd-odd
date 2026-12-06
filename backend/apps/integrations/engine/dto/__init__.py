"""Normalized DTOs of the engine contract (SPEC-03, design.md §3.5); public via ``engine``."""

from apps.integrations.engine.dto.charges import (
    ChargeResult,
    CreateChargeRequest,
    ProviderStatus,
    RefundResult,
    RefundStatus,
)
from apps.integrations.engine.dto.connection import ConnectionResult, ConnectionStatus
from apps.integrations.engine.dto.events import EventKind, ProviderEvent
from apps.integrations.engine.dto.pos import EnsurePos, EnsureStore, ProviderPos, ProviderStore
from apps.integrations.engine.dto.refs import ProviderRef

__all__ = [
    "ChargeResult",
    "ConnectionResult",
    "ConnectionStatus",
    "CreateChargeRequest",
    "EnsurePos",
    "EnsureStore",
    "EventKind",
    "ProviderEvent",
    "ProviderPos",
    "ProviderRef",
    "ProviderStatus",
    "ProviderStore",
    "RefundResult",
    "RefundStatus",
]
