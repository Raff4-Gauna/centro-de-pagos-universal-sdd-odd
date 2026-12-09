"""The ``integrations.provider_request`` log: one per HTTP request sent (SPEC-03 design §3.11).

RNF-ENG-02: who was called, for what, how long it took and how it ended. The request is named by
the path template the adapter passes (``/v1/orders/{id}``), never by its URL, query, headers or
body: they may carry an identifier, a token or the payer's data (C-06, RN-ENG-18).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from uuid import UUID

from apps.common.logging import get_logger
from apps.integrations.engine.capabilities import Operation
from apps.integrations.engine.errors import IntegrationError

REQUEST_EVENT = "integrations.provider_request"

logger = get_logger("apps.integrations.engine")


@dataclass(frozen=True, slots=True)
class RequestName:
    """What names a request in the log; nothing of it is sent."""

    provider_code: str
    operation: Operation
    http_method: str
    route: str
    mutating: bool
    idempotency_key: str | None
    integration_id: UUID | None


def log_request(
    name: RequestName, *, started: float, http_status: int | None, failure: Exception | None
) -> None:
    """Log one request. ``ok`` is a 2xx; a 4xx the adapter translates is already an ``error``.

    ``reason`` is the one of the taxonomy error raised, if any. ``provider_error_code`` stays
    empty: only the adapter reads the provider's body (a follow-up of T-ENG-26 in ``tasks.md``).
    """
    ok = failure is None and http_status is not None and 200 <= http_status <= 299
    reason = failure.reason.value if isinstance(failure, IntegrationError) else None
    log = logger.info if ok else logger.warning
    log(
        REQUEST_EVENT,
        provider_code=name.provider_code,
        operation=name.operation.value,
        http_method=name.http_method,
        route=name.route,
        mutating=name.mutating,
        http_status=http_status,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        outcome="ok" if ok else "error",
        reason=reason,
        provider_error_code=None,
        idempotency_key=name.idempotency_key,
        integration_id=None if name.integration_id is None else str(name.integration_id),
    )
