"""The engine's HTTP client: the only network path of an adapter (SPEC-03 design §7, ADR-0013).

One request per call: no retries (RN-ENG-07; the caller retries), no redirects, verified TLS, no
settings from the environment (proxies, ``.netrc``), and at most 1 MiB of body. A failure becomes
an error of the taxonomy by ``errors.py``, raised outside any ``except`` so nothing keeps the
``httpx`` exception, whose message may repeat the URL (RN-ENG-18).

The total limit of the operation (RNF-ENG-01, design §3.13, ADR-0014): each request runs in an
``httpx.AsyncClient``, on a new event loop, under ``asyncio.timeout`` of what is left of the
operation (``deadline.remaining()``), with the declared phases unchanged; the interface stays
synchronous. With no time left the request is not sent. The client reports its requests to the
scope (``begin_request()``, ``note_write()``); turning a retryable error after a write into
``ProviderUnknown`` is the template method's (``adapter_core.run_hook``), not the client's.
"""

from __future__ import annotations

import asyncio
import json as jsonlib
import re
import time
from collections.abc import Mapping
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx

from apps.integrations.engine.capabilities import Operation
from apps.integrations.engine.deadline import begin_request, note_write, remaining, write_sent
from apps.integrations.engine.errors import (
    AdapterContractError,
    EngineConfigurationError,
    ErrorReason,
    IntegrationError,
)
from apps.integrations.engine.http import errors
from apps.integrations.engine.http.logging import RequestName, log_request
from apps.integrations.engine.values import HttpTimeouts

MAX_BODY = 1024 * 1024
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
METHODS = WRITE_METHODS | {"GET"}
# A path template: letters, digits, ``-_.`` and ``{name}`` holes. No ``@``, ``?`` nor ``//``.
_ROUTE = re.compile(r"(?:/[A-Za-z0-9_.{}-]+)+/?|/")

# Only tests replace it (``tests/fakes/engine.py``).
_transport: httpx.AsyncBaseTransport | None = None


def replace_transport(
    transport: httpx.AsyncBaseTransport | None,
) -> httpx.AsyncBaseTransport | None:
    """Put ``transport`` under every client and return the previous one; for tests."""
    global _transport  # the test hook, like ``replace_registry``
    previous, _transport = _transport, transport
    return previous


class EngineResponse:
    """An answer that is not a 429 nor a 5xx. Its ``repr`` shows only the status, never the body."""

    __slots__ = ("_content", "_provider_code", "headers", "mutating", "status")

    def __init__(
        self,
        provider_code: str,
        status: int,
        headers: httpx.Headers,
        content: bytes,
        *,
        mutating: bool,
    ) -> None:
        self._provider_code, self.status, self.headers = provider_code, status, headers
        self._content, self.mutating = content, mutating

    @property
    def content(self) -> bytes:
        return self._content

    def json(self) -> Any:
        """The decoded body, with ``Decimal`` for every number with a fraction (C-01).

        One that isn't JSON, or has ``NaN`` or ``Infinity``, is ``response_unreadable``.
        """
        try:
            return jsonlib.loads(self._content, parse_float=Decimal, parse_constant=_no_constant)
        except (ValueError, RecursionError):
            pass
        raise errors.unreadable(self._provider_code, mutating=self.mutating)

    def __repr__(self) -> str:
        return f"EngineResponse(status={self.status})"


type _Answer = EngineResponse | IntegrationError | AdapterContractError
# The status received, if any; the answer or the error to raise; and whether the request may have
# been sent (``False`` only with the evidence of design §3.13, rows 1 and 2).
type _Sent = tuple[int | None, _Answer, bool]


class EngineHttpClient:
    """Built by an adapter with its ``http_timeouts``; without them it isn't built (AC-ENG-08)."""

    def __init__(
        self,
        provider_code: str,
        timeouts: HttpTimeouts | None,
        *,
        integration_id: UUID | None = None,
    ) -> None:
        if not isinstance(timeouts, HttpTimeouts):
            raise EngineConfigurationError("http client: the adapter must declare http_timeouts")
        self.provider_code, self.integration_id = provider_code, integration_id
        self._timeout = httpx.Timeout(
            connect=timeouts.connect.total_seconds(),
            read=timeouts.read.total_seconds(),
            write=timeouts.write.total_seconds(),
            pool=timeouts.pool.total_seconds(),
        )
        self._operation = timeouts.operation.total_seconds()

    def request(
        self,
        method: str,
        url: str,
        *,
        operation: Operation,
        route: str,
        mutating: bool | None = None,
        json: object = None,
        params: Mapping[str, str] | None = None,
        headers: Mapping[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> EngineResponse:
        """One request. ``mutating`` comes from the method unless set, e.g. a ``POST`` search.

        ``operation``, ``route`` (the path template) and ``idempotency_key`` name the request in
        the ``integrations.provider_request`` log; none of them is sent. The log shows ``route``,
        so it must be a template such as ``/v1/orders/{id}``, never the URL.
        """
        if method not in METHODS or not isinstance(operation, Operation):
            raise AdapterContractError("http client: unknown method or operation")
        if not isinstance(route, str) or len(route) > 256 or not _ROUTE.fullmatch(route):
            raise AdapterContractError("http client: route must be a path template")
        if idempotency_key is not None and not isinstance(idempotency_key, str):
            raise AdapterContractError("http client: idempotency_key must be text")
        if mutating is None:
            mutating = method in WRITE_METHODS
        # The body is read whole and measured: a compressed one could grow past ``MAX_BODY``.
        given = dict(headers or {})
        if not all(isinstance(text, str) for pair in given.items() for text in pair):
            raise AdapterContractError("http client: header names and values must be text")
        kept = {k: v for k, v in given.items() if k.lower() != "accept-encoding"}
        sent_headers = {**kept, "Accept-Encoding": "identity"}
        try:
            prepared = httpx.Request(method, url, params=params, headers=sent_headers, json=json)
        except (httpx.InvalidURL, httpx.LocalProtocolError, TypeError, ValueError):
            prepared = None
        broken = any("\r" in text or "\n" in text for pair in sent_headers.items() for text in pair)
        if prepared is None or broken or prepared.url.scheme != "https" or not prepared.url.host:
            # A bug of the adapter, not of the provider: nothing was sent (and no URL is shown).
            raise AdapterContractError("http client: invalid https request")
        _require_no_running_loop()
        begin_request()  # a write earlier in the operation starts to count (design §3.13)
        left = remaining()
        if left is None:  # outside an operation: the adapter's own limit
            left = self._operation
        after_write = write_sent()
        name = RequestName(
            self.provider_code,
            operation,
            method,
            route,
            mutating,
            idempotency_key,
            self.integration_id,
        )
        started = time.perf_counter()
        outcome: _Sent
        if left <= 0:  # no time left: the request is not sent (row 1)
            outcome = None, errors.not_sent(self.provider_code, after_write=after_write), False
        else:
            outcome = self._send(prepared, mutating, left, after_write)
        status, answer, sent = outcome
        if isinstance(answer, AdapterContractError):
            raise answer  # httpx refused to write it: nothing was sent, nothing to log
        if mutating and sent:
            note_write()
        if isinstance(answer, Exception):
            log_request(name, started=started, http_status=status, failure=answer)
            raise answer
        log_request(name, started=started, http_status=status, failure=None)
        return answer

    def _send(self, request: httpx.Request, mutating: bool, left: float, after: bool) -> _Sent:
        """Run the exchange on a new event loop, closed without waiting for its executor.

        Not ``asyncio.run``: its ``shutdown_default_executor()`` would wait for the thread of a
        hung DNS lookup and stretch the limit (design §3.13, "Event loop").
        """
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self._exchange(request, mutating, left, after))
        finally:
            _close(loop)

    async def _exchange(
        self, request: httpx.Request, mutating: bool, left: float, after_write: bool
    ) -> _Sent:
        """One request under ``asyncio.timeout(left)``. Only ``httpx`` here: no Django, no log."""
        code = self.provider_code
        status: int | None = None
        try:
            async with asyncio.timeout(left):
                async with httpx.AsyncClient(
                    timeout=self._timeout,
                    follow_redirects=False,
                    trust_env=False,
                    transport=_transport,
                ) as client:
                    response = await client.send(request, stream=True)
                    status = response.status_code
                    try:
                        return status, await _answer(code, response, mutating), True
                    finally:
                        await response.aclose()
        except TimeoutError:
            # The limit passed with the request in flight, in any phase: it may have left (row 3).
            return status, errors.after_sending(code, ErrorReason.TIMEOUT, mutating=mutating), True
        except httpx.LocalProtocolError:
            # The request couldn't be written (e.g. a header with a line break): nothing left.
            return status, AdapterContractError("http client: invalid https request"), False
        except httpx.TransportError as error:
            failure = errors.transport_error(
                code, error, mutating=mutating, after_write=after_write
            )
            return status, failure, not isinstance(error, errors.NOT_SENT)
        except httpx.DecodingError:
            return status, errors.unreadable(code, mutating=mutating), True


def _require_no_running_loop() -> None:
    """The engine is for synchronous code: called from a running loop, nothing is sent."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    raise AdapterContractError("http client: called from a running event loop")


def _close(loop: asyncio.AbstractEventLoop) -> None:
    """Cancel the tasks left, finish the async generators and close; the executor isn't awaited."""
    try:
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        if pending:
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.run_until_complete(loop.shutdown_asyncgens())
    finally:
        loop.close()


async def _answer(
    code: str, response: httpx.Response, mutating: bool
) -> EngineResponse | IntegrationError:
    retry_after = response.headers.get("retry-after")
    failure = errors.status_error(
        code, response.status_code, mutating=mutating, retry_after=retry_after
    )
    if failure is not None:
        return failure
    content = await _read(response)
    if content is None:
        return errors.unreadable(code, mutating=mutating)
    return EngineResponse(code, response.status_code, response.headers, content, mutating=mutating)


async def _read(response: httpx.Response) -> bytes | None:
    """The body if it fits in ``MAX_BODY``; ``None`` if not."""
    declared = response.headers.get("content-length", "")
    if declared.isascii() and declared.isdigit() and int(declared) > MAX_BODY:
        return None
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body += chunk
        if len(body) > MAX_BODY:
            return None
    return bytes(body)


def _no_constant(name: str) -> object:
    raise ValueError(name)  # ``NaN``, ``Infinity``: not a number the contract can hold
