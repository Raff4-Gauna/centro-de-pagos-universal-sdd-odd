"""Runs one adapter hook: log, alert and wrapping of what it raises (SPEC-03 design §3.4, §3.11).

Internal to the engine: the template methods of ``BaseAdapter`` call ``run_operation`` after they
checked the capability and the arguments. The message of an exception that is not of the taxonomy
may repeat the request or a token (RN-ENG-08): it never reaches a log, and the ``ProviderUnknown``
that replaces the exception keeps no reference to it.
Pure Python: no Django, no network.
"""

from __future__ import annotations

import time
import traceback
from collections.abc import Callable
from pathlib import PurePath
from typing import assert_never
from uuid import UUID

from apps.common.logging import get_logger
from apps.integrations.engine.capabilities import Operation
from apps.integrations.engine.dto import (
    ChargeResult,
    ConnectionResult,
    ConnectionStatus,
    ProviderStatus,
)
from apps.integrations.engine.errors import (
    AdapterContractError,
    ContractValueError,
    ErrorReason,
    IntegrationError,
    ProviderRejected,
    ProviderUnknown,
    ProviderValidationError,
)

OPERATION_EVENT = "integrations.provider_operation"
ALERT_EVENT = "integrations.provider_alert"

_MAX_FRAMES = 30  # the innermost ones: a RecursionError has a thousand
_PATH_PARTS = 3  # "providers/fake/adapter.py": enough to find the file, no absolute path

logger = get_logger("apps.integrations.engine")


def run_operation[T](
    operation: Operation,
    hook: Callable[[], T],
    *,
    provider_code: str,
    integration_id: UUID,
    idempotency_key: str | None = None,
) -> T:
    """Return what ``hook`` returns, logging exactly one ``integrations.provider_operation``.

    An ``IntegrationError`` propagates as it is. A ``ContractValueError`` can only come from the
    provider's data here, so it becomes ``ProviderUnknown(invalid_provider_response)`` in any
    operation (Q-327). Any other ``Exception`` becomes ``ProviderUnknown(adapter_error)`` in a
    mutating operation and propagates in a read (Q-310). Other ``BaseException`` always propagate.
    """
    log = logger.bind(
        provider_code=provider_code, operation=operation.value, integration_id=str(integration_id)
    )
    started = time.perf_counter()
    try:
        result = hook()
    except BaseException as error:
        duration_ms = _elapsed_ms(started)
        reason = _reason(operation, error)
        log.warning(
            OPERATION_EVENT,
            outcome="error",
            reason=None if reason is None else reason.value,
            duration_ms=duration_ms,
            idempotency_key=idempotency_key,
        )
        wrap = reason is not None and not isinstance(error, IntegrationError)
        if reason is not None and (wrap or _is_idempotency_conflict(error)):
            log.error(
                ALERT_EVENT,
                alert=True,
                reason=reason.value,
                error_type=type(error).__name__,
                frames=_frames(error),
            )
        if not wrap:
            raise
    else:
        log.info(
            OPERATION_EVENT,
            outcome="ok",
            reason=None,
            duration_ms=_elapsed_ms(started),
            idempotency_key=idempotency_key,
        )
        return result
    # Outside the ``except`` block on purpose: ``from None`` inside it only hides the original
    # exception, which would stay in ``__context__`` with its message (RN-ENG-08).
    raise ProviderUnknown(provider_code=provider_code, reason=reason) from None


# Postconditions (§3.4 step 5). They run inside the callable that ``run_operation`` receives, so a
# violation is logged and, in a mutating operation, wrapped. Messages carry no value (RN-ENG-08).


def require_result[T](operation: Operation, result: object, expected: type[T]) -> T:
    """Return what the hook returned if it has the ``expected`` type."""
    if not isinstance(result, expected):
        raise AdapterContractError(f"_{operation.value}: must return a {expected.__name__}")
    return result


def require_list[T](
    operation: Operation, result: object, item: type[T], limit: int, provider_code: str
) -> tuple[T, ...]:
    """Return a tuple of ``item`` of up to ``limit`` elements, never a truncated one (Q-316)."""
    if not isinstance(result, tuple) or not all(isinstance(element, item) for element in result):
        raise AdapterContractError(f"_{operation.value}: must return a tuple of {item.__name__}")
    if len(result) > limit:
        reason = ErrorReason.TOO_MANY_RESOURCES
        raise ProviderValidationError(provider_code=provider_code, reason=reason)
    return result


def require_connected(operation: Operation, status: ConnectionStatus) -> ConnectionStatus:
    """The hook raises a failure: a returned one would be logged as ``ok`` (Q-332)."""
    if status.result is not ConnectionResult.CONNECTED:
        raise AdapterContractError(f"_{operation.value}: must return CONNECTED or raise")
    return status


def require_nothing(operation: Operation, result: object) -> None:
    """The hook raises to reject: a returned ``False`` must not pass as accepted (C-07)."""
    if result is not None:
        raise AdapterContractError(f"_{operation.value}: must return None or raise")


def require_same(operation: Operation, field: str, returned: object, requested: object) -> None:
    """The hook must answer about what it was asked for."""
    if returned != requested:
        raise AdapterContractError(f"_{operation.value}: returned another {field}")


def require_canceled(charge: ChargeResult, *, provider_code: str) -> ChargeResult:
    """Return a closed or still pending ``charge``; raise if it has payments or is unknown.

    A status without its own case fails type checking and, at run time, raises (RN-ENG-19).
    """
    match charge.status:
        case ProviderStatus.CANCELED | ProviderStatus.EXPIRED | ProviderStatus.FAILED:
            return charge
        case ProviderStatus.PENDING:  # not reported as closed yet: SPEC-06 confirms it
            return charge
        case ProviderStatus.PAID | ProviderStatus.REFUNDED | ProviderStatus.PARTIALLY_REFUNDED:
            reason = ErrorReason.CHARGE_NOT_CANCELABLE
            raise ProviderRejected(provider_code=provider_code, reason=reason)
        case ProviderStatus.UNKNOWN:
            raise ProviderUnknown(provider_code=provider_code)
        case unlisted:
            assert_never(unlisted)


def _reason(operation: Operation, error: BaseException) -> ErrorReason | None:
    """The taxonomy reason of ``error``; ``None`` if it propagates from outside the taxonomy."""
    if isinstance(error, IntegrationError):
        return error.reason
    if isinstance(error, ContractValueError):
        return ErrorReason.INVALID_PROVIDER_RESPONSE
    if isinstance(error, Exception) and operation.mutating:
        return ErrorReason.ADAPTER_ERROR
    return None


def _is_idempotency_conflict(error: BaseException) -> bool:
    return (
        isinstance(error, ProviderValidationError)
        and error.reason is ErrorReason.IDEMPOTENCY_CONFLICT
    )


def _frames(error: BaseException) -> list[str]:
    """``file:line:function`` of the traceback; no message, source line nor local variable."""
    frames = [
        f"{'/'.join(PurePath(frame.f_code.co_filename).parts[-_PATH_PARTS:])}"
        f":{line}:{frame.f_code.co_name}"
        for frame, line in traceback.walk_tb(error.__traceback__)
    ]
    return frames[-_MAX_FRAMES:]


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)
