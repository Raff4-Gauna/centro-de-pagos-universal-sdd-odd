"""The engine's HTTP client: the only network path of an adapter (SPEC-03 design §7, ADR-0013).

One request per call: no retries (RN-ENG-07; the caller retries), no redirects, verified TLS, no
settings from the environment (proxies, ``.netrc``), and at most 1 MiB of body. A failure becomes
an error of the taxonomy by ``errors.py``, raised outside any ``except`` so nothing keeps the
``httpx`` exception, whose message may repeat the URL (RN-ENG-18).
"""

from __future__ import annotations

import json as jsonlib
import re
import time
from collections.abc import Mapping
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx

from apps.integrations.engine.capabilities import Operation
from apps.integrations.engine.errors import (
    AdapterContractError,
    EngineConfigurationError,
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

_transport: httpx.BaseTransport | None = None  # only tests replace it (``tests/fakes/engine.py``)


def replace_transport(transport: httpx.BaseTransport | None) -> httpx.BaseTransport | None:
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
        status, answer = self._send(prepared, mutating)
        if isinstance(answer, AdapterContractError):
            raise answer  # httpx refused to write it: nothing was sent, nothing to log
        if isinstance(answer, Exception):
            log_request(name, started=started, http_status=status, failure=answer)
            raise answer
        log_request(name, started=started, http_status=status, failure=None)
        return answer

    def _send(self, request: httpx.Request, mutating: bool) -> tuple[int | None, _Answer]:
        """The status received, if any, and the answer or the error to raise."""
        code = self.provider_code
        status: int | None = None
        client = httpx.Client(
            timeout=self._timeout, follow_redirects=False, trust_env=False, transport=_transport
        )
        try:
            with client:
                response = client.send(request, stream=True)
                status = response.status_code
                try:
                    return status, _answer(code, response, mutating)
                finally:
                    response.close()
        except httpx.LocalProtocolError:
            # The request couldn't be written (e.g. a header with a line break): nothing left.
            return status, AdapterContractError("http client: invalid https request")
        except httpx.TransportError as error:
            return status, errors.transport_error(code, error, mutating=mutating)
        except httpx.DecodingError:
            return status, errors.unreadable(code, mutating=mutating)


def _answer(
    code: str, response: httpx.Response, mutating: bool
) -> EngineResponse | IntegrationError:
    retry_after = response.headers.get("retry-after")
    failure = errors.status_error(
        code, response.status_code, mutating=mutating, retry_after=retry_after
    )
    if failure is not None:
        return failure
    content = _read(response)
    if content is None:
        return errors.unreadable(code, mutating=mutating)
    return EngineResponse(code, response.status_code, response.headers, content, mutating=mutating)


def _read(response: httpx.Response) -> bytes | None:
    """The body if it fits in ``MAX_BODY``; ``None`` if not."""
    declared = response.headers.get("content-length", "")
    if declared.isascii() and declared.isdigit() and int(declared) > MAX_BODY:
        return None
    body = bytearray()
    for chunk in response.iter_bytes():
        body += chunk
        if len(body) > MAX_BODY:
            return None
    return bytes(body)


def _no_constant(name: str) -> object:
    raise ValueError(name)  # ``NaN``, ``Infinity``: not a number the contract can hold
