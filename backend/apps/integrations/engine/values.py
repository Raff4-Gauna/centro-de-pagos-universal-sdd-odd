"""Common value invariants of the engine contract (SPEC-03, design.md §3.5).

A rejected value raises ``ContractValueError`` (or ``EngineConfigurationError`` for an adapter
declaration) with a fixed message that names the field, never the value (RN-ENG-08, C-06). Money is
never rounded (RN-ENG-14). Pure Python: no Django, no ``httpx``, no network.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from apps.integrations.engine.errors import ContractValueError, EngineConfigurationError

_CENT = Decimal("0.01")
_MAX_DIGITS = 12
_CURRENCY = re.compile(r"[A-Z]{3}")
_IDEMPOTENCY_KEY = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_CONTROL_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})  # Q-328 a): bidi, zero-width, LS/PS

# The engine's ceiling for ``HttpTimeouts.operation`` (Q-334 a), ADR-0014): gunicorn's ``timeout``
# is this plus a margin, so no request of the server outlives its worker.
MAX_OPERATION_TIME = timedelta(seconds=30)


def require_amount(value: object, *, field: str = "amount") -> Decimal:
    """Return ``value`` if it is a ``Decimal`` with exactly 2 places, > 0 and ≤ 12 digits."""
    if (
        type(value) is not Decimal
        or not value.is_finite()
        or value.as_tuple().exponent != -2
        or value <= 0
        or len(value.as_tuple().digits) > _MAX_DIGITS
    ):
        raise ContractValueError(f"{field}: invalid amount")
    return value


def provider_amount(value: object, *, field: str = "amount") -> Decimal:
    """Convert a provider amount to 2 places only if the value does not change (AC-ENG-33)."""
    if type(value) is not Decimal or not value.is_finite():
        raise ContractValueError(f"{field}: invalid provider amount")
    try:
        converted = value.quantize(_CENT)
    except InvalidOperation:
        raise ContractValueError(f"{field}: invalid provider amount") from None
    if converted != value:
        raise ContractValueError(f"{field}: provider amount would be rounded")
    return require_amount(converted, field=field)


def require_currency(value: object, *, field: str = "currency") -> str:
    """Return ``value`` if it has the ISO 4217 shape (three uppercase letters)."""
    if not isinstance(value, str) or not _CURRENCY.fullmatch(value):
        raise ContractValueError(f"{field}: invalid currency")
    return value


def require_utc(value: object, *, field: str = "datetime") -> datetime:
    """Return ``value`` if it is an aware ``datetime`` in UTC; naive or other offsets fail."""
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ContractValueError(f"{field}: must be an aware datetime in UTC")
    return value


def require_idempotency_key(value: object, *, field: str = "idempotency_key") -> str:
    """Return ``value`` if it is a lowercase UUID of 36 characters (RN-ENG-06)."""
    if not isinstance(value, str) or not _IDEMPOTENCY_KEY.fullmatch(value):
        raise ContractValueError(f"{field}: must be a lowercase UUID")
    return value


def require_text(
    value: object,
    max_length: int,
    pattern: str | re.Pattern[str] | None = None,
    *,
    field: str = "text",
) -> str:
    """Return ``value`` if it is a non-empty ``str`` up to ``max_length``, without Cc/Cf/Zl/Zp."""
    if (
        not isinstance(value, str)
        or not 0 < len(value) <= max_length
        or any(unicodedata.category(char) in _CONTROL_CATEGORIES for char in value)
        or (pattern is not None and not re.fullmatch(pattern, value))
    ):
        raise ContractValueError(f"{field}: invalid text")
    return value


def require_external_reference(value: object) -> str:
    """Return the core's charge reference: 1-64 characters of ``[A-Za-z0-9_-]`` (RF-ENG-03)."""
    return require_text(value, 64, r"[A-Za-z0-9_-]+", field="external_reference")


def _positive_timedelta(value: object) -> bool:
    return type(value) is timedelta and value > timedelta(0)


@dataclass(frozen=True, slots=True)
class DurationRange:
    """Closed range ``0 < min ≤ max`` of durations an adapter accepts (RN-ENG-15)."""

    min: timedelta
    max: timedelta

    def __post_init__(self) -> None:
        if not (
            _positive_timedelta(self.min) and _positive_timedelta(self.max) and self.min <= self.max
        ):
            raise EngineConfigurationError("duration_range: requires 0 < min <= max timedeltas")

    def contains(self, duration: timedelta) -> bool:
        return self.min <= duration <= self.max


@dataclass(frozen=True, slots=True)
class HttpTimeouts:
    """Timeouts of every external call (RNF-ENG-01, design §3.5, §3.13).

    Four phases > 0, which ``http/`` maps as they are, and ``operation``: the total limit of one
    operation of the contract with all its requests, > 0 and ≤ ``MAX_OPERATION_TIME``. No relation
    between them is demanded: the phases are not trimmed, the limit cuts them from outside.
    """

    connect: timedelta
    read: timedelta
    write: timedelta
    pool: timedelta
    operation: timedelta

    def __post_init__(self) -> None:
        for name in ("connect", "read", "write", "pool"):
            if not _positive_timedelta(getattr(self, name)):
                message = f"http_timeouts.{name}: must be a positive timedelta"
                raise EngineConfigurationError(message)
        if not (_positive_timedelta(self.operation) and self.operation <= MAX_OPERATION_TIME):
            message = "http_timeouts.operation: must be a positive timedelta up to the engine max"
            raise EngineConfigurationError(message)
