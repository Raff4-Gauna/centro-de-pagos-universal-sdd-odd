"""Total limit per operation: its scope, the write mark and the conversion after a write.

SPEC-03 design §3.13 ("Alcance", "Cuándo cuenta una escritura", "Conversión tras una escritura",
"Operaciones anidadas y la marca"), RNF-ENG-01, RN-ENG-05 (Q-335 a)), AC-ENG-35. No network, no
real ``sleep``: the clock is injected or compared with a tolerance.
"""

from __future__ import annotations

from collections.abc import Callable, MutableMapping
from datetime import timedelta
from decimal import Decimal
from typing import Any, ClassVar

import pytest
from structlog.testing import capture_logs

from apps.integrations.engine import (
    ChargeResult,
    CreateChargeRequest,
    ErrorReason,
    HttpTimeouts,
    IntegrationError,
    ProviderRateLimited,
    ProviderRef,
    ProviderStatus,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
    deadline,
)
from apps.integrations.engine.deadline import (
    begin_request,
    note_write,
    operation_deadline,
    remaining,
    write_sent,
)
from apps.integrations.providers.fake.adapter import FakeAdapter
from tests.integrations.engine.stubs import ChargeStub, make_context, make_request

SECOND = timedelta(seconds=1)
OPERATION = timedelta(seconds=5)
TIMEOUTS = HttpTimeouts(connect=SECOND, read=SECOND, write=SECOND, pool=SECOND, operation=OPERATION)
REF = ProviderRef("pay-1")
PENDING = ChargeResult(REF, "chg_01", ProviderStatus.PENDING, Decimal("1500.00"), "ARS")
OPERATION_EVENT = "integrations.provider_operation"
TOLERANCE = 1.0  # seconds between opening the scope and reading it, on a slow runner


class Untimed(ChargeStub):
    """A charge adapter whose hooks run ``script``; without ``http_timeouts``, like the Fake."""

    def __init__(self, script: Callable[[], Any]) -> None:
        super().__init__(make_context())
        self.script = script

    def _create_charge(self, request: CreateChargeRequest) -> ChargeResult:
        result: ChargeResult = self.script()
        return result

    def _get_charge(self, ref: ProviderRef) -> ChargeResult:
        result: ChargeResult = self.script()
        return result


class Timed(Untimed):
    http_timeouts: ClassVar[HttpTimeouts | None] = TIMEOUTS


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """A monotonic clock the test moves by hand: ``clock[0]`` is "now"."""
    now = [1000.0]
    monkeypatch.setattr(deadline, "monotonic", lambda: now[0])
    return now


def write_then(error: IntegrationError, *, next_request: bool) -> Callable[[], Any]:
    """A hook that writes, optionally starts another request, and raises ``error``."""

    def script() -> Any:
        note_write()
        if next_request:
            begin_request()
        raise error

    return script


def outcome(adapter: Untimed) -> tuple[IntegrationError, list[MutableMapping[str, Any]]]:
    with capture_logs() as logs, pytest.raises(IntegrationError) as caught:
        adapter.create_charge(make_request())
    return caught.value, [log for log in logs if log["event"] == OPERATION_EVENT]


def test_RNF_ENG_01_template_method_opens_operation_deadline() -> None:
    seen: list[tuple[float | None, bool]] = []

    def script() -> ChargeResult:
        seen.append((remaining(), write_sent()))
        return PENDING

    assert Timed(script).get_charge(REF) is PENDING
    [(left, sent)] = seen
    assert left is not None
    assert OPERATION.total_seconds() - TOLERANCE < left <= OPERATION.total_seconds()
    assert sent is False
    assert remaining() is None  # closed after the operation


def test_RNF_ENG_01_no_deadline_without_http_timeouts() -> None:
    assert FakeAdapter.http_timeouts is None
    seen: list[float | None] = []

    def script() -> ChargeResult:
        seen.append(remaining())
        return PENDING

    assert Untimed(script).get_charge(REF) is PENDING
    assert seen == [None]
    with operation_deadline(None):
        assert remaining() is None
        note_write()
        begin_request()
        assert write_sent() is False


def test_RNF_ENG_01_nested_deadline_keeps_nearest_and_restores(clock: list[float]) -> None:
    longer = HttpTimeouts(
        connect=SECOND, read=SECOND, write=SECOND, pool=SECOND, operation=SECOND * 9
    )
    with operation_deadline(TIMEOUTS):
        assert remaining() == 5.0
        clock[0] += 1
        with operation_deadline(longer):  # 9 s from now ends later: the outer 4 s win
            assert remaining() == 4.0
        with operation_deadline(HttpTimeouts(**{**_phases(), "operation": SECOND * 2})):
            assert remaining() == 2.0  # the nearest is the inner one
            clock[0] += 1
            assert remaining() == 1.0
        assert remaining() == 3.0  # the outer limit is back
        clock[0] += 4
        assert remaining() == -1.0  # it may go below zero: the client decides what to do
    assert remaining() is None


def test_RNF_ENG_01_write_sent_scoped_to_operation() -> None:
    note_write()
    begin_request()
    assert write_sent() is False  # without a scope there is no mark
    with operation_deadline(TIMEOUTS):
        assert write_sent() is False  # nothing left behind by the calls outside
        note_write()
        begin_request()
        assert write_sent() is True
    assert write_sent() is False
    with operation_deadline(TIMEOUTS):
        assert write_sent() is False  # the next operation starts clean


@pytest.mark.parametrize("raises", [False, True])
def test_AC_ENG_35_nested_write_mark_visible_to_outer_operation(
    clock: list[float], raises: bool
) -> None:
    inner = HttpTimeouts(**{**_phases(), "operation": SECOND * 2})
    with operation_deadline(TIMEOUTS):
        try:
            with operation_deadline(inner):
                note_write()
                begin_request()
                assert remaining() == 2.0
                if raises:
                    raise ProviderUnavailable(provider_code="stub")
        except ProviderUnavailable:
            pass
        assert write_sent() is True
        assert remaining() == 5.0  # ContextVar.reset brought back the outer limit
    assert write_sent() is False


def test_RNF_ENG_01_write_counts_from_next_request() -> None:
    with operation_deadline(TIMEOUTS):
        begin_request()  # a request before any write changes nothing
        assert write_sent() is False
        note_write()
        assert write_sent() is False  # the write's own outcome keeps its classification
        begin_request()
        assert write_sent() is True
        note_write()  # a second write sees the first one as previous
        assert write_sent() is True


@pytest.mark.parametrize("raises", [False, True])
def test_AC_ENG_35_nested_pending_write_becomes_sent_for_outer(raises: bool) -> None:
    with operation_deadline(TIMEOUTS):
        try:
            with operation_deadline(TIMEOUTS):
                note_write()  # the nested write ends without another request
                assert write_sent() is False
                if raises:
                    raise ProviderUnavailable(provider_code="stub")
        except ProviderUnavailable:
            pass
        assert write_sent() is True  # for the outer one everything now comes after the write
    with operation_deadline(TIMEOUTS):
        note_write()
    with operation_deadline(TIMEOUTS):
        assert write_sent() is False  # the outermost scope does not carry it anywhere


def test_AC_ENG_35_outer_hook_retryable_after_nested_write_is_unknown() -> None:
    def nested_script() -> ChargeResult:
        note_write()  # its write ends and nothing else starts inside the nested operation
        return PENDING

    nested = Timed(nested_script)

    def outer_script() -> Any:
        assert nested.create_charge(make_request()) is PENDING
        raise ProviderUnavailable(provider_code="stub")  # no request of its own

    error, logs = outcome(Timed(outer_script))
    assert type(error) is ProviderUnknown
    assert error.reason is ErrorReason.PROVIDER_UNKNOWN
    assert [log["reason"] for log in logs] == [None, "provider_unknown"]


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ProviderUnavailable(provider_code="stub"), ErrorReason.PROVIDER_UNKNOWN),
        (
            ProviderUnavailable(provider_code="stub", reason=ErrorReason.CONNECTION_FAILED),
            ErrorReason.PROVIDER_UNKNOWN,
        ),
        (
            ProviderUnavailable(provider_code="stub", reason=ErrorReason.TIMEOUT),
            ErrorReason.TIMEOUT,
        ),
        (
            ProviderUnavailable(provider_code="stub", reason=ErrorReason.RESPONSE_UNREADABLE),
            ErrorReason.RESPONSE_UNREADABLE,
        ),
        (
            ProviderRateLimited(provider_code="stub", retry_after=SECOND * 7),
            ErrorReason.PROVIDER_UNKNOWN,
        ),
    ],
    ids=["unavailable", "connection_failed", "timeout", "unreadable", "rate_limited"],
)
def test_AC_ENG_35_hook_raised_retryable_after_write_is_unknown(
    error: IntegrationError, reason: ErrorReason
) -> None:
    raised, logs = outcome(Timed(write_then(error, next_request=True)))
    assert type(raised) is ProviderUnknown
    assert raised.retryable is False
    assert raised.reason is reason
    assert raised.provider_code == "stub"
    assert not hasattr(raised, "retry_after")
    assert raised.__cause__ is None
    assert raised.__suppress_context__ is True
    [log] = logs
    assert log["reason"] == reason.value  # provider_operation shows the final class's reason


@pytest.mark.parametrize(
    "error",
    [
        ProviderUnavailable(provider_code="stub"),
        ProviderRateLimited(provider_code="stub", retry_after=SECOND),
    ],
)
def test_RN_ENG_05_hook_retryable_after_only_the_write_unchanged(error: IntegrationError) -> None:
    # Q-326 a): the "not processed" of the write's own response keeps its class.
    raised, logs = outcome(Timed(write_then(error, next_request=False)))
    assert raised is error
    assert [log["reason"] for log in logs] == [error.reason.value]


def test_RN_ENG_05_non_retryable_after_write_unchanged() -> None:
    error = ProviderValidationError(provider_code="stub")
    raised, _ = outcome(Timed(write_then(error, next_request=True)))
    assert raised is error
    retryable = ProviderUnavailable(provider_code="stub")
    raised, _ = outcome(Untimed(write_then(retryable, next_request=True)))
    assert raised is retryable  # without a scope there is no mark, so nothing to convert


def test_RNF_ENG_01_deadline_restored_after_hook_raises() -> None:
    with operation_deadline(TIMEOUTS):
        before = remaining()
        error, _ = outcome(
            Timed(write_then(ProviderUnavailable(provider_code="stub"), next_request=False))
        )
        assert type(error) is ProviderUnavailable
        after = remaining()
        assert before is not None
        assert after is not None
        assert after <= before
        assert before - after < TOLERANCE
    assert remaining() is None
    assert write_sent() is False


def _phases() -> dict[str, timedelta]:
    return {"connect": SECOND, "read": SECOND, "write": SECOND, "pool": SECOND}
