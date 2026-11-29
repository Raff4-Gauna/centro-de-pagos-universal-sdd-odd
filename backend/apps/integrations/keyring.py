"""The keyring of the credential cipher (ADR-0003 §4, design.md §3.4, RNF-INT-02).

``Keyring(active_id, keys)``: the master keys by id and the id every new seal uses. Immutable and
validated on construction: ids ``^[a-z0-9-]{1,32}$``, keys of exactly 32 bytes (AES-256), at least
one key, and the active id among them. Its ``repr`` names the ids, never a byte of a key.

``parse_keyring(raw_keys, active_id)``: the text form of ``INTEGRATIONS_CREDENTIAL_KEYS``,
``id:key`` pairs separated by commas, each key in base64url (with or without padding), and of
``INTEGRATIONS_CREDENTIAL_ACTIVE_KEY``. Repeated ids are rejected. A ``KeyringError`` names the id
or the position of the bad entry and never echoes the entry: a malformed one may be a key.

``get_keyring()``: the keyring of the settings (``INTEGRATIONS_CREDENTIAL_KEYS`` and
``INTEGRATIONS_CREDENTIAL_ACTIVE_KEY``, ``SecretStr`` read by ``config.settings.env``), parsed on
every call: settings do not change in a process and parsing is cheap, and no copy outlives the
operation that asked for it. ``IntegrationsConfig.ready()`` already refused to start without a valid
one (``checks.py``, Q-435).

``TEST_KEYRING_*``: the fixed synthetic keyring of ``config.settings.test``, here and not in the
settings module so that ``checks.py`` can compare against the same bytes in prod without importing
the test settings (ADR-0003 §4, history). Built from a fixed pattern: no key text in the repo.

Stdlib only, except ``get_keyring()``, which reads ``django.conf.settings`` when called.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any, NoReturn

KEY_BYTES = 32
KEY_ID_PATTERN = re.compile(r"[a-z0-9-]{1,32}")
_BASE64URL = re.compile(r"[A-Za-z0-9_-]+={0,2}")

# The synthetic keyring of the suite (config.settings.test): reserved id and fixed bytes, both
# refused in prod by checks.py.
TEST_KEYRING_ACTIVE_ID = "test"
TEST_KEYRING_KEY = bytes(range(KEY_BYTES))
TEST_KEYRING_TEXT = (
    f"{TEST_KEYRING_ACTIVE_ID}:{base64.urlsafe_b64encode(TEST_KEYRING_KEY).decode().rstrip('=')}"
)


class KeyringError(ValueError):
    """An invalid keyring. The message carries ids or positions, never key material."""


def _valid_id(key_id: object) -> bool:
    return isinstance(key_id, str) and KEY_ID_PATTERN.fullmatch(key_id) is not None


class Keyring:
    __slots__ = ("_active_id", "_keys")

    _active_id: str
    _keys: Mapping[str, bytes]

    def __init__(self, active_id: str, keys: Mapping[str, bytes]) -> None:
        if not keys:
            raise KeyringError("the keyring has no keys")
        for position, (key_id, key) in enumerate(keys.items(), start=1):
            if not _valid_id(key_id):
                raise KeyringError(f"key {position}: the id must match {KEY_ID_PATTERN.pattern}")
            if not isinstance(key, bytes) or len(key) != KEY_BYTES:
                raise KeyringError(f"key {key_id!r}: it must be exactly {KEY_BYTES} bytes")
        if not _valid_id(active_id):
            raise KeyringError(f"the active id must match {KEY_ID_PATTERN.pattern}")
        if active_id not in keys:
            raise KeyringError(f"the active id {active_id!r} is not in the keyring")
        object.__setattr__(self, "_active_id", active_id)
        object.__setattr__(self, "_keys", MappingProxyType(dict(keys)))

    @property
    def active_id(self) -> str:
        return self._active_id

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._keys))

    def active_key(self) -> bytes:
        return self._keys[self._active_id]

    def get(self, key_id: str) -> bytes | None:
        """The key of ``key_id``, or ``None`` when this keyring does not hold it."""
        return self._keys.get(key_id)

    def __setattr__(self, name: str, value: Any) -> NoReturn:
        raise AttributeError("Keyring is immutable")

    def __delattr__(self, name: str) -> NoReturn:
        raise AttributeError("Keyring is immutable")

    def __reduce__(self) -> NoReturn:
        raise TypeError("a Keyring is never pickled: it would carry the keys")

    def __repr__(self) -> str:
        return f"Keyring(active={self._active_id!r}, ids={list(self.ids)!r})"

    __str__ = __repr__


def _b64decode(text: str) -> bytes | None:
    """``None`` when invalid; the caller raises outside the ``except`` (no chained context)."""
    try:
        return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        return None


def _decode_key(key_id: str, text: str) -> bytes:
    if not _BASE64URL.fullmatch(text):
        raise KeyringError(f"key {key_id!r}: it is not base64url")
    key = _b64decode(text)
    if key is None:
        raise KeyringError(f"key {key_id!r}: it is not base64url")
    if len(key) != KEY_BYTES:
        raise KeyringError(f"key {key_id!r}: it must decode to exactly {KEY_BYTES} bytes")
    return key


def _entries(raw_keys: str) -> Iterable[tuple[str, str]]:
    for position, entry in enumerate(raw_keys.split(","), start=1):
        key_id, separator, text = entry.strip().partition(":")
        if not separator or not text.strip():
            raise KeyringError(f"entry {position}: it is not id:key")
        if not _valid_id(key_id.strip()):
            raise KeyringError(f"entry {position}: the id must match {KEY_ID_PATTERN.pattern}")
        yield key_id.strip(), text.strip()


def parse_keyring(raw_keys: str, active_id: str) -> Keyring:
    """The keyring of ``INTEGRATIONS_CREDENTIAL_KEYS`` and ``…_ACTIVE_KEY`` (ADR-0003 §4)."""
    if not isinstance(raw_keys, str) or not raw_keys.strip():
        raise KeyringError("the keyring has no keys")
    if not isinstance(active_id, str):
        raise KeyringError("the active id must be text")
    keys: dict[str, bytes] = {}
    for key_id, text in _entries(raw_keys):
        if key_id in keys:
            raise KeyringError(f"key {key_id!r}: the id is repeated")
        keys[key_id] = _decode_key(key_id, text)
    return Keyring(active_id.strip(), keys)


def get_keyring() -> Keyring:
    """The settings' keyring; ``KeyringError`` if it is missing or invalid (never its values)."""
    from django.conf import settings

    return parse_keyring(
        settings.INTEGRATIONS_CREDENTIAL_KEYS.get_secret_value(),
        settings.INTEGRATIONS_CREDENTIAL_ACTIVE_KEY.get_secret_value(),
    )
