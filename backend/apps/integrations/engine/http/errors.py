"""From an HTTP answer or failure to the engine's taxonomy (SPEC-03 design §3.7, ADR-0013).

Whether the request writes decides the class (RN-ENG-05, RN-ENG-11; Q-326 a)): once a request
that writes may have reached the provider, a 5xx or a failure is an ambiguous result
(``ProviderUnknown``, not retryable); in a read it is ``ProviderUnavailable`` (retryable). Only a
failure before sending is ``connection_failed`` in both, unless a write of the same operation
already went out (design §3.13, RNF-ENG-01): then a request that never left is
``ProviderUnknown(timeout)``. Nothing from ``httpx`` or the provider
(message, URL, body) is kept: the errors carry only the provider code and the reason (RN-ENG-18).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

import httpx

from apps.integrations.engine.errors import (
    ContractValueError,
    ErrorReason,
    IntegrationError,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRateLimited,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.engine.values import require_utc

# The request didn't leave: no connection, or no free one in the pool.
NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
_SECONDS = re.compile(r"[0-9]{1,10}")
_DEFAULT_4XX: dict[int, type[IntegrationError]] = {
    400: ProviderValidationError,
    422: ProviderValidationError,
    401: ProviderAuthError,
    403: ProviderAuthError,
    404: ProviderNotFound,
}


def after_sending(
    provider_code: str, reason: ErrorReason | None, *, mutating: bool
) -> IntegrationError:
    """A failure once the request may have reached the provider: ambiguous if it writes."""
    error = ProviderUnknown if mutating else ProviderUnavailable
    return error(provider_code=provider_code, reason=reason)


def status_error(
    provider_code: str,
    status: int,
    *,
    mutating: bool,
    retry_after: str | None = None,
    now: datetime | None = None,
) -> IntegrationError | None:
    """The error of a 429 or a 5xx; ``None`` for a 2xx to 4xx, which the adapter translates."""
    if status == 429:
        wait = parse_retry_after(retry_after, now or datetime.now(UTC))
        return ProviderRateLimited(provider_code=provider_code, retry_after=wait)
    if 500 <= status <= 599:
        return after_sending(provider_code, None, mutating=mutating)
    return None


def not_sent(provider_code: str, *, after_write: bool) -> IntegrationError:
    """A request that never left (design §3.13, rows 1 and 2): no connection or no time left.

    ``connection_failed`` and retryable; ``ProviderUnknown(timeout)`` once a write of the operation
    went out, because repeating the operation could repeat that write (RN-ENG-11, RNF-ENG-01).
    """
    if after_write:
        return ProviderUnknown(provider_code=provider_code, reason=ErrorReason.TIMEOUT)
    return ProviderUnavailable(provider_code=provider_code, reason=ErrorReason.CONNECTION_FAILED)


def transport_error(
    provider_code: str, error: httpx.TransportError, *, mutating: bool, after_write: bool = False
) -> IntegrationError:
    """The error of a request that failed without an answer; raise it ``from None``.

    ``after_write``: a write of the same operation already went out (``deadline.write_sent()``).
    """
    if isinstance(error, NOT_SENT):
        return not_sent(provider_code, after_write=after_write)
    # Any other failure may come after sending: a write is ambiguous (RN-ENG-11).
    timed_out = isinstance(error, httpx.TimeoutException)
    return after_sending(
        provider_code, ErrorReason.TIMEOUT if timed_out else None, mutating=mutating
    )


def unreadable(provider_code: str, *, mutating: bool) -> IntegrationError:
    """An answer whose body can't be read or is over the limit (ADR-0013)."""
    return after_sending(provider_code, ErrorReason.RESPONSE_UNREADABLE, mutating=mutating)


def default_4xx_error(
    provider_code: str, status: int, *, provider_error_code: str | None = None
) -> IntegrationError:
    """The usual meaning of a 4xx, for an adapter whose provider has nothing more specific.

    A 409 is a plain rejection here: an idempotency conflict is told apart by the adapter.
    """
    if isinstance(status, bool) or not isinstance(status, int) or not 400 <= status <= 499:
        raise ContractValueError("status: must be a 4xx")
    error = _DEFAULT_4XX.get(status, ProviderRejected)
    return error(provider_code=provider_code, provider_error_code=provider_error_code)


def parse_retry_after(value: str | None, now: datetime) -> timedelta | None:
    """``Retry-After`` in seconds or as an HTTP date; ``None`` if absent or unreadable.

    A date already past is no wait. ``now`` must be in UTC.
    """
    require_utc(now, field="now")
    text = (value or "").strip()
    if _SECONDS.fullmatch(text):
        return timedelta(seconds=int(text))
    try:
        when = parsedate_to_datetime(text)
    except ValueError:
        return None
    if when.tzinfo is None:  # RFC 9110 dates are GMT; "-0000" parses without a zone
        when = when.replace(tzinfo=UTC)
    return max(when - now, timedelta(0))
