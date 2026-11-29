"""Stable external keys of the provider's Store and POS (RN-INT-12, RN-INT-23, design.md §4.6).

Pure: no Django. ``store_key(integration_id, branch_id)`` and ``pos_key(integration_id, branch_id,
name)`` are ``"hub"`` + the first 32 hex digits of a SHA-256: opaque (no readable data of the
organization, the branch or the register), the same for the same input in every call and process,
and never the same for a Store and a POS. The adapter uses them as the external id of "create if it
does not exist" (RN-MP-13): a double click or a retry after a timeout asks for the same resource
and does not duplicate it. The register's name enters as ``name_key``, so " Caja 1 " and "caja 1"
ask for the same POS, as the unique name of the register makes them collide.
"""

from __future__ import annotations

import hashlib
import uuid

from apps.integrations.domain.names import name_key

PREFIX = "hub"
DIGEST_HEX_LENGTH = 32
_VERSION = "cpu-external-key-v1"


def _key(kind: str, *parts: str) -> str:
    material = "|".join((_VERSION, kind, *parts)).encode("utf-8")
    return PREFIX + hashlib.sha256(material).hexdigest()[:DIGEST_HEX_LENGTH]


def _uuid(value: uuid.UUID) -> str:
    if not isinstance(value, uuid.UUID):
        raise TypeError("the ids of an external key are UUIDs")
    return str(value)


def store_key(integration_id: uuid.UUID, branch_id: uuid.UUID) -> str:
    """The external id of the Store of a branch link (RN-INT-23)."""
    return _key("store", _uuid(integration_id), _uuid(branch_id))


def pos_key(integration_id: uuid.UUID, branch_id: uuid.UUID, name: str) -> str:
    """The external id of the POS of a cash register (RN-INT-12)."""
    return _key("pos", _uuid(integration_id), _uuid(branch_id), name_key(name))
