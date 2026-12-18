"""What the secret suite shares: synthetic secrets, the search for them and where it looks.

A secret has a random ``core`` whose letters appear in no identifier, word or hash of the Hub. The
search looks for any piece of that core, also upper or lower case, in base64 or in hex: a prefix, a
suffix, an encoded copy or a mask that keeps the first or the last 4 is a leak too (RN-INT-04).
"""

from __future__ import annotations

import base64
import json
import logging
import re
import secrets
import sys
import traceback
from dataclasses import asdict
from typing import Any

import pytest
from django.core.cache import caches
from django.core.cache.backends.locmem import LocMemCache
from django.db import connection

from apps.common.audit.sinks import RecordingSink
from apps.integrations.engine import (
    ConnectionStatus,
    EnsurePos,
    EnsureStore,
    ProviderPos,
    ProviderRef,
    ProviderStore,
)
from apps.integrations.providers.fake.adapter import FakeAdapter

_LETTERS = "qwxzkvjQWXZKVJ"  # no hexadecimal digit: a UUID or a hash never matches
_PLAIN_PIECE, _ENCODED_PIECE = 8, 16
_MASK_PIECES = range(4, _PLAIN_PIECE)


def new_core() -> str:
    """Random letters without an ``xx``, which the search reads as the start of a mask."""
    while True:
        core = "".join(secrets.choice(_LETTERS) for _ in range(32))
        if "xx" not in core.lower():
            return core


def new_set() -> dict[str, str]:
    """A whole ``credentials`` section for the fake, one different core in each secret."""
    # The quotes, backslash and accent make ``repr``, JSON and a URL escape the second one.
    return {"api_token": f"fake-{new_core()}", "webhook_secret": f"ñ\"'\\ {new_core()}"}


def core_of(secret: str) -> str:
    return secret[-32:]


def _pieces(text: str, size: int) -> set[str]:
    folded = text.lower()
    return {folded[start : start + size] for start in range(len(folded) - size + 1)}


def needles(core: str) -> set[str]:
    """The pieces of ``core`` and of its encodings, in lower case."""
    raw = core.encode()
    found = _pieces(core, _PLAIN_PIECE) | _pieces(raw.hex(), _ENCODED_PIECE)
    for shift in range(3):  # base64 depends on where in the text the secret starts
        encoded = base64.b64encode(b"\0" * shift + raw).decode().rstrip("=")
        # The first and the last characters mix in the neighbors of the secret.
        found |= _pieces(encoded[4:-2], _ENCODED_PIECE)
    return found


def _masked(core: str) -> re.Pattern[str]:
    """The first or last characters of ``core`` alone, as a mask (``****WXYZ``) leaves them.

    So few letters may come up by chance inside a token or a ciphertext: they count only with their
    exact case and as a whole word. An escape (of JSON or ``repr``) or an ``xx`` may precede it.
    """
    ends = "|".join(end for size in _MASK_PIECES for end in (core[:size], core[-size:]))
    before = r"(?:(?<![A-Za-z0-9])|(?<=\\u[0-9a-f]{4})|(?<=\\x[0-9a-f]{2})|(?<=[xX]{2}))"
    return re.compile(rf"{before}(?:{ends})(?![A-Za-z0-9])")


def leaks(text: str, *values: str) -> list[str]:
    """The secrets of ``values`` found, whole or in part, in ``text``."""
    folded = text.lower()
    return [
        value
        for value in values
        if any(piece in folded for piece in needles(core_of(value)))
        or _masked(core_of(value)).search(text)
    ]


def assert_clean(places: dict[str, str], *values: str) -> None:
    """No place has any of ``values``; the failure names the places, never prints the text."""
    assert values
    assert all(places.values()), f"nothing to search: {[k for k, v in places.items() if not v]}"
    dirty = [name for name, text in places.items() if leaks(text, *values)]
    assert dirty == [], f"a secret leaked in: {', '.join(dirty)}"


class SpyAdapter(FakeAdapter):
    """The fake, remembering the credentials it was given: the proof that a secret arrived."""

    received: list[dict[str, str]] = []  # noqa: RUF012 - emptied by the fixture of each test

    def _test_connection(self) -> ConnectionStatus:
        self.remember()
        return super()._test_connection()

    def _ensure_store(self, request: EnsureStore) -> ProviderRef:
        self.remember()
        return super()._ensure_store(request)

    def _list_stores(self) -> tuple[ProviderStore, ...]:
        self.remember()
        return super()._list_stores()

    def _ensure_pos(self, request: EnsurePos) -> ProviderRef:
        self.remember()
        return super()._ensure_pos(request)

    def _list_pos(self, store_ref: ProviderRef | None) -> tuple[ProviderPos, ...]:
        self.remember()
        return super()._list_pos(store_ref)

    def remember(self) -> None:
        values = self.context.credentials
        type(self).received.append({name: values.get(name) for name in sorted(values.names())})


class LogWatch(logging.Handler):
    """Every record as the code handed it over, before the redaction that stdout gets.

    The platform's redaction hides the value of a key like ``token``: a log that only it saves is
    already a mistake of the module, so the suite looks at both sides.
    """

    def __init__(self) -> None:
        super().__init__(logging.NOTSET)
        self.texts: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.texts.append(repr(vars(record)))
        logged = record.msg.get("exc_info") if isinstance(record.msg, dict) else None
        error = sys.exc_info()[1]
        if error is not None and (logged or record.exc_info):
            self.texts.append("".join(traceback.format_exception(error)))


class Watch:
    """Logs, audit events, answers, tables and cache of one path, read at the end."""

    def __init__(
        self, capsys: pytest.CaptureFixture[str], handler: LogWatch, sink: RecordingSink
    ) -> None:
        self._capsys, self._handler, self.sink = capsys, handler, sink
        self._stdout = ""
        self.answers: list[str] = []

    def answer(self, response: Any) -> Any:
        self.answers.append(f"{list(response.items())} {response.content.decode()}")
        return response

    def read_logs(self) -> list[dict[str, Any]]:
        captured = self._capsys.readouterr()
        assert captured.err == ""
        self._stdout += captured.out
        return [json.loads(line) for line in self._stdout.splitlines()]

    def messages(self) -> set[str]:
        return {line["message"] for line in self.read_logs()}

    def actions(self) -> list[str]:
        return [str(event.action) for event in self.sink.events]

    def places(self) -> dict[str, str]:
        """What to search, by name. An empty list still has its brackets: check what ran apart."""
        self.read_logs()
        return {
            "logs on stdout": self._stdout,
            "log records": "\n".join(self._handler.texts),
            "answers": repr(self.answers),
            "audit events": repr([asdict(event) for event in self.sink.events]),
            "database": database_text(),
            "cache": cache_text(),
        }


def cache_text() -> str:
    """Every key and pickled value of the cache, which in the tests is the memory of the process."""
    cache = caches["default"]
    assert isinstance(cache, LocMemCache)
    entries: dict[str, bytes] = vars(cache)["_cache"]
    return repr([f"{key} {value.decode('latin-1')}" for key, value in entries.items()])


def database_text() -> str:
    """Every row of every table by plain SQL, as a backup has it; binary columns also decoded."""
    texts: list[str] = []
    with connection.cursor() as cursor:
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        for (table,) in cursor.fetchall():
            name = connection.ops.quote_name(table)
            cursor.execute(f"SELECT row_to_json(t)::text FROM {name} t")  # noqa: S608 - own tables
            for (row,) in cursor.fetchall():
                texts.append(f"{table} {row}")
                texts += [_decoded(value) for value in json.loads(row).values()]
    return "\n".join(texts)


def _decoded(value: object) -> str:
    """A ``bytea`` (``\\x…`` in JSON) as characters, one per byte."""
    if not isinstance(value, str) or not value.startswith("\\x"):
        return ""
    return bytes.fromhex(value[2:]).decode("latin-1")
