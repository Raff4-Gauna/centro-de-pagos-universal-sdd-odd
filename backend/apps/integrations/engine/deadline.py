"""Scope of one provider operation: its total limit and its write mark (SPEC-03 design §3.13).

The template method opens the scope around every hook (``adapter_core.run_hook``), so every
operation of every adapter is covered without the adapter doing anything (ADR-0012, ADR-0014). The
HTTP client reads ``remaining()`` and reports its requests with ``begin_request()`` and
``note_write()``; the template method reads ``write_sent()`` to turn a retryable error after a
write into ``ProviderUnknown`` (RN-ENG-05, Q-335 a)).

The scope lives in a ``ContextVar``: each thread has its own (gunicorn *gthread*) and it never
reaches Celery. A nested operation keeps the nearest limit and **shares** the write mark of the
outermost one, so a write of the nested operation is not lost when ``reset`` restores the outer
scope. Pure Python: no Django, no ``httpx``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic

from apps.integrations.engine.values import HttpTimeouts


@dataclass(slots=True)
class _WriteMark:
    """Mutable cell, one per outermost operation, shared by the nested ones."""

    pending: bool = False  # a request that writes ended (and it was not "never sent")
    sent: bool = False  # and then another request of the operation started


@dataclass(frozen=True, slots=True)
class _Scope:
    deadline: float  # on the ``monotonic`` clock
    write: _WriteMark


_scope: ContextVar[_Scope | None] = ContextVar("integrations_operation_scope", default=None)


@contextmanager
def operation_deadline(timeouts: HttpTimeouts | None) -> Iterator[None]:
    """Open the scope of one operation for ``timeouts.operation``; with ``None``, open nothing.

    Inside another scope the nearest limit wins and the write mark is the same cell. On the way out,
    also when the body raises, the previous scope comes back; a nested scope also turns a pending
    write into a sent one: that write is over, so for the outer operation all that follows is after
    it (non-blocking 1 of the reviewer on ``c79ada1`` in #296).
    """
    if timeouts is None:
        yield
        return
    limit = monotonic() + timeouts.operation.total_seconds()
    outer = _scope.get()
    if outer is None:
        scope = _Scope(limit, _WriteMark())
    else:
        scope = _Scope(min(limit, outer.deadline), outer.write)
    token = _scope.set(scope)
    try:
        yield
    finally:
        _scope.reset(token)
        if outer is not None and scope.write.pending:
            scope.write.sent = True


def remaining() -> float | None:
    """Seconds until the limit (``<= 0`` once it passed); ``None`` without an open scope."""
    scope = _scope.get()
    return None if scope is None else scope.deadline - monotonic()


def note_write() -> None:
    """A request that writes ended and may have been sent; without a scope, nothing."""
    scope = _scope.get()
    if scope is not None:
        scope.write.pending = True


def begin_request() -> None:
    """Another request starts: a previous write of the operation starts to count."""
    scope = _scope.get()
    if scope is not None and scope.write.pending:
        scope.write.sent = True


def write_sent() -> bool:
    """Whether a write went out and a later request of the operation started; ``False`` outside."""
    scope = _scope.get()
    return scope is not None and scope.write.sent
