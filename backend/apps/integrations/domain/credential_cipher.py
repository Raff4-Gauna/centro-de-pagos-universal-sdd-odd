"""AES-256-GCM envelope of a credential set (ADR-0003 §1-§3, design.md §3.4, RNF-INT-02).

``seal`` encrypts the secret fields of one set, as canonical JSON (UTF-8, sorted keys, no spaces;
at most 16 KiB), with the keyring's **active** key and a fresh 12-byte nonce from ``os.urandom``
on every call, also on a re-encryption. ``open_sealed`` decrypts with the key **of the row**
(``Sealed.key_id``), never trying another one. The envelope is the row of ``CredentialSet``:
``key_id``, ``format_version`` (``1``) and ``blob`` = nonce ‖ ciphertext ‖ 16-byte tag.

The additional data binds the ciphertext to its organization, its integration and its key id
(``aad``): a blob copied to another row, another organization or relabeled with another key id
does not decrypt. Failures are typed and say nothing about the content:
``CredentialKeyUnavailable`` (the row's key is not in the keyring; not the provider's fault, the
integration does not become ``credentials_invalid``) and ``CredentialDecryptError`` (bad tag, wrong
binding, unknown format, or a plaintext that is not a set). No value, blob, nonce or key reaches a
message, a ``repr`` or a log (``C-06``, ``C-16``).

Pure: no Django, no network, no database. The keyring arrives as an argument.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

if TYPE_CHECKING:
    from apps.integrations.keyring import Keyring

FORMAT_VERSION = 1
NONCE_BYTES = 12
TAG_BYTES = 16
MAX_PLAINTEXT_BYTES = 16 * 1024
AAD_PREFIX = b"cpu:integration-credentials:v1|"


class CredentialCipherError(Exception):
    """A credential set that cannot be read. The message never carries content."""


class CredentialDecryptError(CredentialCipherError):
    def __init__(self) -> None:
        super().__init__("the credential set could not be decrypted")


class CredentialKeyUnavailable(CredentialCipherError):  # noqa: N818 - name fixed by ADR-0003 §5
    """The row's key id is not in the keyring. The id is not secret (ADR-0003 §5)."""

    def __init__(self, key_id: str) -> None:
        self.key_id = key_id
        super().__init__(f"the keyring has no key {key_id!r}")


@dataclass(frozen=True, kw_only=True)
class Sealed:
    """What a ``CredentialSet`` row stores; its ``repr`` shows the key id, never the blob."""

    key_id: str
    format_version: int = FORMAT_VERSION
    blob: bytes = field(repr=False)

    def __str__(self) -> str:
        return repr(self)


def aad(organization_id: uuid.UUID, integration_id: uuid.UUID, key_id: str) -> bytes:
    """``cpu:integration-credentials:v1|<org>|<integration>|<key_id>``, UUIDs canonical."""
    if not isinstance(organization_id, uuid.UUID) or not isinstance(integration_id, uuid.UUID):
        raise TypeError("aad needs the organization and the integration as UUIDs")
    return AAD_PREFIX + f"{organization_id}|{integration_id}|{key_id}".encode()


def _canonical(secrets: Mapping[str, str]) -> bytes:
    if not isinstance(secrets, Mapping) or not all(
        isinstance(name, str) and isinstance(value, str) for name, value in secrets.items()
    ):
        raise TypeError("seal needs a mapping of field names to text values")
    data = json.dumps(dict(secrets), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    encoded = data.encode("utf-8")
    if len(encoded) > MAX_PLAINTEXT_BYTES:
        raise ValueError(f"the secret fields exceed {MAX_PLAINTEXT_BYTES} bytes")
    return encoded


def seal(
    keyring: Keyring,
    organization_id: uuid.UUID,
    integration_id: uuid.UUID,
    secrets: Mapping[str, str],
) -> Sealed:
    """The secret fields encrypted with the active key and a new nonce (ADR-0003 §1, §3)."""
    plaintext = _canonical(secrets)
    key_id = keyring.active_id
    nonce = os.urandom(NONCE_BYTES)
    binding = aad(organization_id, integration_id, key_id)
    ciphertext = AESGCM(keyring.active_key()).encrypt(nonce, plaintext, binding)
    return Sealed(key_id=key_id, format_version=FORMAT_VERSION, blob=nonce + ciphertext)


def open_sealed(
    keyring: Keyring,
    organization_id: uuid.UUID,
    integration_id: uuid.UUID,
    sealed: Sealed,
) -> dict[str, str]:
    """The secret fields, decrypted with the row's key (ADR-0003 §3)."""
    binding = aad(organization_id, integration_id, sealed.key_id)
    key = keyring.get(sealed.key_id)
    if key is None:
        raise CredentialKeyUnavailable(sealed.key_id)
    blob = bytes(sealed.blob)
    if sealed.format_version != FORMAT_VERSION or len(blob) < NONCE_BYTES + TAG_BYTES:
        raise CredentialDecryptError
    plaintext = _decrypt(key, blob, binding)
    if plaintext is None:
        raise CredentialDecryptError
    secrets = _parse(plaintext)
    if not isinstance(secrets, dict) or not all(
        isinstance(name, str) and isinstance(value, str) for name, value in secrets.items()
    ):
        raise CredentialDecryptError
    return secrets


# The failures are raised by the caller, outside any ``except``: ``from None`` would still leave
# the original in ``__context__`` (a ``JSONDecodeError`` keeps the plaintext in ``.doc``, a
# ``UnicodeDecodeError`` the bytes in ``.object``), and a traceback or an error report prints it.


def _decrypt(key: bytes, blob: bytes, binding: bytes) -> bytes | None:
    try:
        return AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], binding)
    except InvalidTag:
        return None


def _parse(plaintext: bytes) -> object:
    """The decoded JSON, or ``None`` (never a valid set) when it is not UTF-8 JSON."""
    try:
        return json.loads(plaintext.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
