"""Webhook templates of ``BaseAdapter``: arguments and postconditions (SPEC-03 design §3.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import Operation
from tests.integrations.engine.stubs import ChargeStub, make_context, rejected_before_hook

NOW = datetime(2026, 12, 8, 12, tzinfo=UTC)
HEADERS = {"X-Signature": "Sig-Secret"}
QUERY = {"Data.Id": "pay-1"}
BODY = b'{"id": "body-secret"}\xff'  # not valid UTF-8: nobody may decode it on the way
EVENT = engine.ProviderEvent("notice-1", engine.EventKind.OTHER, None, None, NOW)


def rejected(field: str, operation: Operation, *args: object) -> None:
    adapter = ChargeStub(make_context())
    error = rejected_before_hook(engine.ContractValueError, adapter, operation, *args)
    assert str(error).startswith(f"{field}: ")
    assert "secret" not in str(error).lower()


def test_RN_ENG_09_header_keys_are_lowercased() -> None:
    adapter = ChargeStub(make_context(), verify_webhook=None)
    with capture_logs() as logs:
        adapter.verify_webhook(HEADERS, QUERY, BODY, NOW)
    ((operation, (headers, query, raw_body, now)),) = adapter.calls
    assert operation is Operation.VERIFY_WEBHOOK
    assert headers == {"x-signature": "Sig-Secret"}  # the value stays as it came
    assert HEADERS == {"X-Signature": "Sig-Secret"}
    assert query == {"Data.Id": "pay-1"}  # the query is case sensitive
    assert raw_body is BODY
    assert now is NOW
    assert [(log["operation"], log["outcome"]) for log in logs] == [("verify_webhook", "ok")]
    assert "secret" not in str(logs).lower()


@pytest.mark.parametrize("raw_body", [None, "{}", bytearray(b"{}"), memoryview(b"{}")])
def test_AC_ENG_22_verify_webhook_requires_bytes_and_aware_now(raw_body: object) -> None:
    rejected("raw_body", Operation.VERIFY_WEBHOOK, HEADERS, QUERY, raw_body, NOW)
    rejected("raw_body", Operation.PARSE_WEBHOOK, raw_body)
    argentina = NOW.astimezone(timezone(timedelta(hours=-3)))
    for now in (None, NOW.timestamp(), NOW.replace(tzinfo=None), argentina):
        rejected("now", Operation.VERIFY_WEBHOOK, HEADERS, QUERY, BODY, now)


@pytest.mark.parametrize("bad", [None, [("a", "b")], {"secret": None}, {b"secret": "x"}])
def test_RN_ENG_09_ambiguous_or_bad_headers_rejected_before_hook(bad: object) -> None:
    rejected("headers", Operation.VERIFY_WEBHOOK, bad, QUERY, BODY, NOW)
    rejected("query", Operation.VERIFY_WEBHOOK, HEADERS, bad, BODY, NOW)
    repeated = {"X-Signature": "secret-1", "x-signature": "secret-2"}
    rejected("headers", Operation.VERIFY_WEBHOOK, repeated, QUERY, BODY, NOW)


@pytest.mark.parametrize("result", [False, True, 0, "", EVENT])
def test_RN_ENG_09_verify_webhook_fails_closed(result: object) -> None:
    adapter = ChargeStub(make_context(), verify_webhook=result)
    with capture_logs() as logs, pytest.raises(engine.AdapterContractError) as caught:
        adapter.verify_webhook(HEADERS, QUERY, BODY, NOW)
    assert str(caught.value) == "_verify_webhook: must return None or raise"
    assert [log["outcome"] for log in logs] == ["error"]


def test_RN_ENG_09_verification_error_propagates() -> None:
    error = engine.WebhookVerificationError(provider_code="stub")
    with capture_logs() as logs, pytest.raises(engine.WebhookVerificationError) as caught:
        ChargeStub(make_context(), verify_webhook=error).verify_webhook(HEADERS, QUERY, BODY, NOW)
    assert caught.value is error
    assert [(log["outcome"], log["reason"]) for log in logs] == [("error", error.reason.value)]


def test_RN_ENG_09_parse_webhook_returns_the_event_of_the_hook() -> None:
    adapter = ChargeStub(make_context(), parse_webhook=EVENT)
    with capture_logs() as logs:
        assert adapter.parse_webhook(BODY) is EVENT
    ((operation, (raw_body,)),) = adapter.calls
    assert operation is Operation.PARSE_WEBHOOK
    assert raw_body is BODY
    assert [(log["operation"], log["outcome"]) for log in logs] == [("parse_webhook", "ok")]


@pytest.mark.parametrize("result", [None, {"dedup_key": "notice-1"}])
def test_RN_ENG_09_parse_webhook_requires_a_provider_event(result: object) -> None:
    with capture_logs() as logs, pytest.raises(engine.AdapterContractError) as caught:
        ChargeStub(make_context(), parse_webhook=result).parse_webhook(BODY)
    assert str(caught.value) == "_parse_webhook: must return a ProviderEvent"
    assert [log["outcome"] for log in logs] == ["error"]
