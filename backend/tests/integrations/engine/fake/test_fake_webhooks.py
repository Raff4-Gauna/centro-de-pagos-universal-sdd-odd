"""The signed notices of the fake provider (SPEC-03 design §3.9; AC-ENG-22, RN-ENG-09)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from apps.integrations import engine
from apps.integrations.engine import Capability, ErrorReason, EventKind, ProviderRef
from apps.integrations.providers.fake import webhooks
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import RAW_MARKER, world
from tests.integrations.engine.stubs import make_context

SECRET = "fake-secret-one"  # noqa: S105
NOW = datetime(2026, 12, 9, 12, tzinfo=UTC)
TOO_OLD, SIGNATURE = ErrorReason.WEBHOOK_TOO_OLD, ErrorReason.WEBHOOK_SIGNATURE_INVALID


def fake(secret: str | None = SECRET) -> FakeAdapter:
    values = {"api_token": "fake-valid-1"} | ({} if secret is None else {"webhook_secret": secret})
    return FakeAdapter(replace(make_context(), credentials=engine.Credentials(values)))


def notice(sent: datetime = NOW, **fields_: Any) -> tuple[dict[str, str], bytes]:
    defaults = {"event_id": "evt-1", "ref": "fake-chg-1", "account": "fake-acct-1"}
    return webhooks.notice(SECRET, sent, kind=EventKind.CHARGE, **(defaults | fields_))


def rejected(headers: dict[str, str], body: bytes, adapter: FakeAdapter | None = None) -> object:
    with pytest.raises(engine.WebhookVerificationError) as caught:
        (adapter or fake()).verify_webhook(headers, {}, body, NOW)
    return caught.value.reason


def test_RF_ENG_05_fake_declares_webhooks_with_five_minutes() -> None:
    assert FakeAdapter.capabilities == frozenset(Capability)
    assert FakeAdapter.webhook_max_age == timedelta(minutes=5)


def test_AC_ENG_22_signed_notice_is_accepted() -> None:
    headers, body = notice(NOW - timedelta(minutes=5))
    upper = {name.upper(): value for name, value in headers.items()}
    assert fake().verify_webhook(upper, {"any": "query"}, body, NOW) is None
    assert world.operations == []


def test_AC_ENG_22_altered_byte_rejected() -> None:
    headers, body = notice()
    for position in (0, len(body) // 2, len(body) - 1):
        altered = bytearray(body)
        altered[position] ^= 1
        assert rejected(headers, bytes(altered)) is SIGNATURE
    stamp = str(int(headers[webhooks.TIMESTAMP]) + 1)  # a newer date with the same signature
    assert rejected(headers | {webhooks.TIMESTAMP: stamp}, body) is SIGNATURE


def test_AC_ENG_22_older_than_tolerance_rejected() -> None:
    headers, body = notice(NOW - timedelta(minutes=5, seconds=1))
    assert rejected(headers, body) is TOO_OLD
    # The signature goes first: an unsigned date says nothing.
    assert rejected(headers | {webhooks.SIGNATURE: "0" * 64}, body) is SIGNATURE


def test_RN_ENG_09_a_future_date_is_not_too_old() -> None:
    # RN-ENG-09 only rejects older notices; a clock margin is a pending question (O-14).
    headers, body = notice(NOW + timedelta(days=3650))
    assert fake().verify_webhook(headers, {}, body, NOW) is None


@pytest.mark.parametrize(
    "change",
    [
        {webhooks.SIGNATURE: ""},
        {webhooks.SIGNATURE: "é" * 64},
        {webhooks.SIGNATURE: "\udcff" * 64},  # can't even be encoded
        {webhooks.TIMESTAMP: ""},
        {webhooks.TIMESTAMP: "-1"},
        {webhooks.TIMESTAMP: "1e9"},
        {webhooks.TIMESTAMP: "9" * 12},
        {webhooks.TIMESTAMP: "١٧٦٥"},  # digits, but not ASCII ones
    ],
)
def test_RN_ENG_09_bad_headers_are_a_bad_signature(change: dict[str, str]) -> None:
    headers, body = notice()
    assert rejected(headers | change, body) is SIGNATURE
    assert rejected({}, body) is SIGNATURE


def test_RN_ENG_09_a_too_long_timestamp_is_rejected_even_signed() -> None:
    stamp, body = "9" * 12, notice()[1]
    headers = {webhooks.TIMESTAMP: stamp, webhooks.SIGNATURE: webhooks.sign(SECRET, stamp, body)}
    assert rejected(headers, body) is SIGNATURE


@pytest.mark.parametrize("secret", [None, "", "fake-secret-two"])
def test_RN_ENG_09_without_the_same_secret_nothing_is_authentic(secret: str | None) -> None:
    headers, body = notice()
    assert rejected(headers, body, fake(secret)) is SIGNATURE
    if not secret:  # not even signed with an empty secret
        headers, body = webhooks.notice("", NOW, event_id="evt-1", kind=EventKind.CHARGE)
        assert rejected(headers, body, fake(secret)) is SIGNATURE


def test_AC_ENG_22_resent_event_same_dedup_key_without_state() -> None:
    first = fake().parse_webhook(notice(NOW)[1])
    # Same id, other bytes: keys in another order and the date with another offset.
    reordered = dict(reversed(json.loads(notice()[1]).items()))
    reordered["occurred"] = NOW.astimezone(timezone(timedelta(hours=-3))).isoformat()
    resent = fake().parse_webhook(json.dumps(reordered, indent=1).encode())
    other = fake().parse_webhook(notice(event_id="evt-2")[1])
    assert first == resent
    assert first.dedup_key == hashlib.sha256(b"evt-1").hexdigest()
    assert first.dedup_key != other.dedup_key
    assert first == engine.ProviderEvent(
        first.dedup_key, EventKind.CHARGE, ProviderRef("fake-chg-1"), "fake-acct-1", NOW
    )
    assert "status" not in {field.name for field in fields(first)}
    assert "evt-1" not in first.dedup_key
    assert RAW_MARKER not in repr(first)


def test_RF_ENG_09_notice_without_ref_nor_account() -> None:
    raw = webhooks.notice(SECRET, NOW, event_id="evt-3", kind=EventKind.OTHER)[1]
    event = fake().parse_webhook(raw)
    assert (event.kind, event.provider_ref, event.account_id) == (EventKind.OTHER, None, None)


def body_with(**changes: object) -> bytes:
    body = json.loads(notice()[1]) | changes
    return json.dumps({name: value for name, value in body.items() if value is not ...}).encode()


@pytest.mark.parametrize(
    "raw_body",
    [
        b"",
        b"not json",
        b"\xff",
        b"[]",
        b'"evt-1"',
        body_with(id=...),
        body_with(id=1),
        body_with(id=""),
        b"[" * 100_000,
        body_with(type="payment"),
        body_with(ref="", type="charge"),
        body_with(ref="with space"),
        body_with(account=" "),
        body_with(occurred="yesterday"),
        body_with(occurred="2026-12-09T12:00:00"),
        body_with(occurred="9999-12-31T23:59:59-03:00"),
    ],
)
def test_RN_ENG_09_unparseable_body_is_webhook_unparseable(raw_body: bytes) -> None:
    with pytest.raises(engine.ProviderValidationError) as caught:
        fake().parse_webhook(raw_body)
    assert caught.value.reason is ErrorReason.WEBHOOK_UNPARSEABLE
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None  # nothing keeps the body
