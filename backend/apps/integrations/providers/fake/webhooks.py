"""Signed notices of the fake provider (SPEC-03 design §3.9 and §7; RN-ENG-09, RN-ENG-17).

The signature is an HMAC-SHA256 of ``timestamp + "." + raw_body`` with ``webhook_secret``. A notice
only says what to look up: never a status.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

from apps.integrations.engine import ErrorReason, EventKind, ProviderEvent, ProviderRef
from apps.integrations.providers.fake.world import RAW_MARKER

SIGNATURE, TIMESTAMP = "x-fake-signature", "x-fake-timestamp"
_SECONDS = re.compile(r"[0-9]{1,11}")  # up to year 5138: ``datetime`` can't overflow


def sign(secret: str, timestamp: str, raw_body: bytes) -> str:
    """Over the timestamp header as it comes, not over its number."""
    message = f"{timestamp}.".encode() + raw_body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def notice(
    secret: str,
    sent: datetime,
    *,
    event_id: str,
    kind: EventKind,
    ref: str = "",
    account: str = "",
    occurred: datetime | None = None,
) -> tuple[dict[str, str], bytes]:
    """Headers and body of a notice as the fake provider sends it: for tests and dev."""
    body = {
        "id": event_id,
        "type": kind.value,
        "ref": ref,
        "account": account,
        "occurred": (occurred or sent).isoformat(),
        "internal_note": RAW_MARKER,
    }
    raw_body, timestamp = json.dumps(body).encode(), str(int(sent.timestamp()))
    return {SIGNATURE: sign(secret, timestamp, raw_body), TIMESTAMP: timestamp}, raw_body


def problem(
    secret: str | None,
    headers: Mapping[str, str],
    raw_body: bytes,
    now: datetime,
    max_age: timedelta,
) -> ErrorReason | None:
    """Why the notice is rejected; ``None`` if it is authentic and recent.

    Without a secret nothing can be authentic. The age is checked after the signature: an
    unsigned timestamp says nothing.
    """
    signature, stamp = headers.get(SIGNATURE, ""), headers.get(TIMESTAMP, "")
    if not secret or not _SECONDS.fullmatch(stamp) or not signature.isascii():
        return ErrorReason.WEBHOOK_SIGNATURE_INVALID
    expected = sign(secret, stamp, raw_body).encode()
    if not hmac.compare_digest(expected, signature.encode()):
        return ErrorReason.WEBHOOK_SIGNATURE_INVALID
    if now - datetime.fromtimestamp(int(stamp), UTC) > max_age:
        return ErrorReason.WEBHOOK_TOO_OLD
    return None


def parse(raw_body: bytes) -> ProviderEvent | None:
    """The event of a verified notice; ``None`` if the body is not one of the fake.

    ``dedup_key`` is the same if the provider resends it. Nothing raised here keeps the body:
    the caller raises its error outside any ``except``.
    """
    try:
        return _read(raw_body)
    # A body of other types or without a field; ``ContractValueError`` is a ``ValueError``.
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return None


def _read(raw_body: bytes) -> ProviderEvent:
    body = json.loads(raw_body)
    event_id, occurred = body["id"], datetime.fromisoformat(body["occurred"])
    if not isinstance(event_id, str) or not event_id:
        raise ValueError  # without an id every notice would be a duplicate of the others
    return ProviderEvent(
        dedup_key=hashlib.sha256(event_id.encode()).hexdigest(),
        kind=EventKind(body["type"]),
        provider_ref=ProviderRef(body["ref"]) if body["ref"] else None,
        account_id=body["account"] or None,
        # Without a zone it can't be converted: the DTO rejects it.
        occurred_at=occurred if occurred.tzinfo is None else occurred.astimezone(UTC),
    )
