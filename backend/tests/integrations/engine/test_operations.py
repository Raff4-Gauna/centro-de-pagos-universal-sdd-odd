"""``run_operation``: one log per operation, and what leaves the hook (SPEC-03 design §3.4, §3.11).

The hooks are plain functions: no adapter, no database, no network.
"""

from __future__ import annotations

import json
import traceback
import uuid
from collections.abc import Callable, Mapping
from types import SimpleNamespace
from typing import Any, NoReturn

import pytest
from structlog.testing import capture_logs

from apps.common.domain.redaction import redact_mapping
from apps.integrations.engine import operations
from apps.integrations.engine.capabilities import MUTATING_OPERATIONS, Operation
from apps.integrations.engine.errors import (
    AdapterContractError,
    ContractValueError,
    ErrorReason,
    IntegrationError,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.engine.operations import run_operation

OPERATION_EVENT = "integrations.provider_operation"
ALERT_EVENT = "integrations.provider_alert"
INTEGRATION_ID = uuid.UUID(int=7)
IDEMPOTENCY_KEY = str(uuid.UUID(int=0xABC))
# What a foreign message may repeat; joined at runtime so no source line spells it whole.
SENTINEL = "-".join(("synthetic", "request", "value"))
READ_OPERATIONS = sorted(set(Operation) - MUTATING_OPERATIONS)

type Event = Mapping[str, Any]


def run[T](operation: Operation, hook: Callable[[], T]) -> T:
    return run_operation(
        operation,
        hook,
        provider_code="fake",
        integration_id=INTEGRATION_ID,
        idempotency_key=IDEMPOTENCY_KEY,
    )


def run_failing(operation: Operation, error: BaseException) -> tuple[BaseException, list[Event]]:
    """What leaves ``run_operation`` when the hook raises ``error``, and every event logged."""

    def failing_hook() -> NoReturn:
        raise error

    with capture_logs() as logs, pytest.raises(BaseException) as caught:  # noqa: PT011
        run(operation, failing_hook)
    return caught.value, list(logs)


def assert_operation(event: Event, operation: Operation, outcome: str, reason: str | None) -> None:
    assert event["duration_ms"] >= 0
    assert {**event, "duration_ms": 0} == {
        "event": OPERATION_EVENT,
        "log_level": "info" if outcome == "ok" else "warning",
        "provider_code": "fake",
        "operation": operation.value,
        "outcome": outcome,
        "reason": reason,
        "duration_ms": 0,
        "idempotency_key": IDEMPOTENCY_KEY,
        "integration_id": str(INTEGRATION_ID),
    }


def assert_alert(event: Event, operation: Operation, reason: str, error_type: str) -> None:
    assert event["frames"][-1].endswith(":failing_hook")
    assert {**event, "frames": []} == {
        "event": ALERT_EVENT,
        "log_level": "error",
        "alert": True,
        "provider_code": "fake",
        "operation": operation.value,
        "reason": reason,
        "error_type": error_type,
        "frames": [],
        "integration_id": str(INTEGRATION_ID),
    }


@pytest.mark.parametrize("operation", sorted(MUTATING_OPERATIONS))
@pytest.mark.parametrize("error_class", [KeyError, AdapterContractError])
def test_AC_ENG_25_foreign_exception_in_mutating_becomes_unknown_with_alert(
    operation: Operation, error_class: type[Exception]
) -> None:
    raised, logs = run_failing(operation, error_class(SENTINEL))
    assert type(raised) is ProviderUnknown
    assert (raised.reason, raised.retryable) == (ErrorReason.ADAPTER_ERROR, False)
    assert raised.provider_code == "fake"
    operation_event, alert = logs
    assert_operation(operation_event, operation, "error", "adapter_error")
    assert_alert(alert, operation, "adapter_error", error_class.__name__)


@pytest.mark.parametrize("operation", READ_OPERATIONS)
@pytest.mark.parametrize("error_class", [KeyError, AdapterContractError])
def test_AC_ENG_25_foreign_exception_in_read_propagates(
    operation: Operation, error_class: type[Exception]
) -> None:
    error = error_class(SENTINEL)
    raised, logs = run_failing(operation, error)
    assert raised is error
    (operation_event,) = logs
    assert_operation(operation_event, operation, "error", None)
    assert SENTINEL not in repr(logs)


@pytest.mark.parametrize("operation", [Operation.GET_CHARGE, Operation.CREATE_CHARGE])
@pytest.mark.parametrize("error_class", [KeyboardInterrupt, SystemExit])
def test_RN_ENG_05_base_exception_is_never_wrapped(
    operation: Operation, error_class: type[BaseException]
) -> None:
    error = error_class()
    raised, logs = run_failing(operation, error)
    assert raised is error
    (operation_event,) = logs
    assert_operation(operation_event, operation, "error", None)


@pytest.mark.parametrize("operation", list(Operation))
def test_AC_ENG_33_contract_value_error_in_hook_becomes_invalid_provider_response(
    operation: Operation,
) -> None:
    raised, logs = run_failing(operation, ContractValueError("amount: invalid"))
    assert type(raised) is ProviderUnknown
    assert (raised.reason, raised.retryable) == (ErrorReason.INVALID_PROVIDER_RESPONSE, False)
    operation_event, alert = logs
    assert_operation(operation_event, operation, "error", "invalid_provider_response")
    assert_alert(alert, operation, "invalid_provider_response", "ContractValueError")


def test_RNF_ENG_02_provider_operation_log_fields() -> None:
    result = object()
    with capture_logs() as logs:
        assert run(Operation.CREATE_CHARGE, lambda: result) is result
    (event,) = logs
    assert_operation(event, Operation.CREATE_CHARGE, "ok", None)


@pytest.mark.parametrize(
    "error",
    [
        ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT),
        ProviderRejected(provider_code="fake"),
        ProviderValidationError(provider_code="fake"),
    ],
    ids=lambda error: type(error).__name__,
)
@pytest.mark.parametrize("operation", [Operation.GET_CHARGE, Operation.REFUND])
def test_RNF_ENG_02_taxonomy_error_propagates_with_its_reason(
    operation: Operation, error: IntegrationError
) -> None:
    raised, logs = run_failing(operation, error)
    assert raised is error
    (event,) = logs
    assert_operation(event, operation, "error", error.reason.value)


def test_RNF_ENG_02_idempotency_key_is_not_redacted(capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    run(Operation.CREATE_CHARGE, lambda: None)
    # The line the process prints: the platform's whole chain ran, redaction included.
    event = json.loads(capsys.readouterr().out)
    assert event["message"] == OPERATION_EVENT
    assert event["component"] == "apps.integrations.engine"
    assert event["idempotency_key"] == IDEMPOTENCY_KEY
    assert event["integration_id"] == str(INTEGRATION_ID)
    assert (event["provider_code"], event["operation"]) == ("fake", "create_charge")


@pytest.mark.parametrize("error_class", [RuntimeError, ContractValueError])
def test_RN_ENG_08_alert_frames_without_exception_message(error_class: type[Exception]) -> None:
    def leaky_hook() -> None:
        local_value = SENTINEL
        try:
            raise ValueError(local_value)
        except ValueError as cause:
            raise error_class(f"body was {local_value}") from cause

    with capture_logs() as logs, pytest.raises(ProviderUnknown) as caught:
        run(Operation.CREATE_CHARGE, leaky_hook)

    frames = logs[1]["frames"]
    line = leaky_hook.__code__.co_firstlineno + 5
    assert frames[-1] == f"integrations/engine/test_operations.py:{line}:leaky_hook"
    assert all(frame.count(":") == 2 for frame in frames)
    assert redact_mapping(logs[1])["frames"] == frames

    error = caught.value
    assert error.__cause__ is None
    assert error.__context__ is None  # not just hidden: nothing can walk back to the message
    rendered = "".join(traceback.format_exception(error))
    for text in (repr(logs), str(error), repr(error), rendered):
        assert SENTINEL not in text
        assert "body was" not in text


def test_RN_ENG_08_alert_keeps_the_30_innermost_frames() -> None:
    def deep_hook(depth: int) -> None:
        if depth == 0:
            innermost_error()
        deep_hook(depth - 1)

    def innermost_error() -> NoReturn:
        raise RuntimeError

    with capture_logs() as logs, pytest.raises(ProviderUnknown):
        run(Operation.CREATE_CHARGE, lambda: deep_hook(40))
    frames = logs[1]["frames"]
    assert len(frames) == 30
    assert frames[-1].endswith(":innermost_error")


def test_RN_ENG_08_caller_exception_is_suppressed_and_hook_message_is_gone() -> None:
    def leaky_hook() -> NoReturn:
        raise RuntimeError(SENTINEL)

    caller_error = LookupError("caller")
    try:
        raise caller_error
    except LookupError:
        with pytest.raises(ProviderUnknown) as caught:
            run(Operation.CREATE_CHARGE, leaky_hook)
    assert caught.value.__context__ is caller_error
    assert caller_error.__context__ is None
    assert caught.value.__suppress_context__ is True


@pytest.mark.parametrize("fails", [False, True])
def test_RNF_ENG_02_duration_is_in_milliseconds(
    monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    clock = SimpleNamespace(perf_counter=iter([10.0, 10.25]).__next__)
    monkeypatch.setattr(operations, "time", clock)
    error = ProviderUnavailable(provider_code="fake")
    if fails:
        logs = run_failing(Operation.GET_CHARGE, error)[1]
    else:
        with capture_logs() as captured:
            run(Operation.GET_CHARGE, lambda: None)
        logs = list(captured)
    assert [event["duration_ms"] for event in logs] == [250.0]


@pytest.mark.parametrize("operation", [Operation.GET_CHARGE, Operation.CREATE_CHARGE])
def test_RN_ENG_05_idempotency_conflict_logs_alert(operation: Operation) -> None:
    error = ProviderValidationError(provider_code="fake", reason=ErrorReason.IDEMPOTENCY_CONFLICT)
    raised, logs = run_failing(operation, error)
    assert raised is error
    operation_event, alert = logs
    assert_operation(operation_event, operation, "error", "idempotency_conflict")
    assert_alert(alert, operation, "idempotency_conflict", "ProviderValidationError")
