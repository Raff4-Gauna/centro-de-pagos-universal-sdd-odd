"""Connection, event and POS DTOs of the engine contract (SPEC-03, design.md §3.5). Pure."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, asdict, fields, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from apps.integrations.engine import (
    ConnectionResult,
    ConnectionStatus,
    ContractValueError,
    EnsurePos,
    EnsureStore,
    ErrorReason,
    EventKind,
    ProviderEvent,
    ProviderPos,
    ProviderRef,
    ProviderStore,
)

MARKER = "fake-provider-marker-1"
OCCURRED = datetime(2026, 12, 6, 15, 30, tzinfo=UTC)
EVENT = ProviderEvent(
    "fake-dedup-1", EventKind.CHARGE, ProviderRef("fake-ref-1"), "fake-account-1", OCCURRED
)


def event(**overrides: Any) -> ProviderEvent:
    return replace(EVENT, **overrides)


def test_AC_ENG_10_connection_status_invariants() -> None:
    r, acc = ConnectionResult, "fake-account-1"
    c, a, u = r.CONNECTED, r.AUTH_INVALID, r.UNREACHABLE
    ok = ConnectionStatus(c, account_id=acc)
    assert (ok.account_id, ok.reason) == (acc, None)
    assert ConnectionStatus(u, reason=ErrorReason.TIMEOUT).reason is ErrorReason.TIMEOUT
    assert [r.value for r in ConnectionResult] == ["connected", "auth_invalid", "unreachable"]
    timeout, auth = ErrorReason.TIMEOUT, ErrorReason.PROVIDER_AUTH_ERROR
    invalid: list[tuple[Any, ...]] = [(c,), (c, "a b"), (c, acc, timeout), (a,), (a, acc, auth)]
    for args in [*invalid, (u, None, "t"), ("connected", acc)]:
        with pytest.raises(ContractValueError):
            ConnectionStatus(*args)
    with pytest.raises(FrozenInstanceError):
        ok.account_id = "other"  # type: ignore[misc]


def test_AC_ENG_10_connection_status_repr_has_no_credentials() -> None:
    assert [f.name for f in fields(ConnectionStatus)] == ["result", "account_id", "reason"]
    status = ConnectionStatus(ConnectionResult.AUTH_INVALID, reason=ErrorReason.PROVIDER_AUTH_ERROR)
    for text in (repr(status), str(status), str(asdict(status))):
        assert "credential" not in text.lower()


def test_RF_ENG_07_account_id_fits_128() -> None:
    assert ConnectionStatus(ConnectionResult.CONNECTED, account_id="a" * 128).account_id
    with pytest.raises(ContractValueError, match=r"^account_id: invalid text$"):
        ConnectionStatus(ConnectionResult.CONNECTED, account_id="a" * 129)


def test_RF_ENG_09_event_kind_values() -> None:
    assert {k.value for k in EventKind} == {"charge", "refund", "other"}
    assert event(kind=EventKind.OTHER, provider_ref=None, account_id=None).provider_ref is None
    with pytest.raises(ContractValueError, match=r"^provider_ref: must be a ProviderRef$"):
        event(kind=EventKind.REFUND, provider_ref=None)
    with pytest.raises(ContractValueError, match=r"^kind: invalid event kind$"):
        event(kind="charge")
    with pytest.raises(ContractValueError, match=r"^dedup_key: invalid text$"):
        event(dedup_key="k" * 256)


def test_AC_ENG_19_provider_event_rejects_naive_occurred_at() -> None:
    naive = datetime(2026, 12, 6, 15, 30)  # noqa: DTZ001 - the naive datetime is the case under test
    for value in (naive, OCCURRED.astimezone(timezone(timedelta(hours=-3)))):
        with pytest.raises(ContractValueError, match=r"^occurred_at: must be an aware"):
            event(occurred_at=value)


def test_AC_ENG_22_provider_event_has_no_state_field() -> None:
    names = {f.name for f in fields(ProviderEvent)}
    assert names == {"dedup_key", "kind", "provider_ref", "account_id", "occurred_at"}
    assert not names & {"status", "state", "provider_status"}
    assert event() == event()


def test_AC_ENG_23_provider_event_has_no_raw_fields() -> None:
    names = {f.name for f in fields(ProviderEvent)}
    assert not names & {"raw", "raw_body", "body", "extra", "payload"}
    with pytest.raises(TypeError):
        event(raw=MARKER)
    assert MARKER not in repr(event())


def test_RN_ENG_12_ensure_store_data_read_only_and_not_in_repr() -> None:
    source: dict[str, object] = {"address": MARKER}
    request = EnsureStore(external_key="hub-store_1", name="Store A", data=source)
    source["address"] = "changed"
    assert request.data["address"] == MARKER
    with pytest.raises(TypeError):
        request.data["address"] = "other"  # type: ignore[index]
    assert MARKER not in repr(request)
    with pytest.raises(ContractValueError, match=r"^external_key: invalid text$"):
        EnsureStore(external_key="k" * 65, name="Store A", data={})
    with pytest.raises(ContractValueError, match=r"^data: must be a mapping$"):
        EnsureStore(external_key="k1", name="Store A", data=[])  # type: ignore[arg-type]


def test_RN_ENG_12_store_and_pos_dto_invariants() -> None:
    store = ProviderRef("fake-store-1")
    assert ProviderStore(store, "Store A").name == "Store A"
    assert ProviderPos(store, "Pos 1", None).store_ref is None
    assert EnsurePos("hub-pos_1", store, "Pos 1").store_ref == store
    bad: list[tuple[Any, tuple[Any, ...], str]] = [
        (ProviderStore, (store, "n" * 256), "name: invalid text"),
        (ProviderPos, (store, "Pos 1", "fake-store-1"), "store_ref: must be a ProviderRef"),
        (EnsurePos, ("pos 1", store, "Pos 1"), "external_key: invalid text"),
        (EnsurePos, ("p1", None, "Pos 1"), "store_ref: must be a ProviderRef"),
    ]
    for cls, args, message in bad:
        with pytest.raises(ContractValueError, match=f"^{message}$"):
            cls(*args)
