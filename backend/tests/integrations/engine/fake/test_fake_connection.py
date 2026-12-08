"""``FakeAdapter``: declaration, ``test_connection`` and ``FakeWorld`` (SPEC-03 design §3.9)."""

from __future__ import annotations

import json
from dataclasses import asdict, replace

import pytest
from django.conf import LazySettings
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import ConnectionResult as Result
from apps.integrations.engine import ConnectionStatus, Credentials, ErrorReason, Operation, loading
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import OperationRecord, Outcome, world
from tests.fakes.engine import registry_override
from tests.integrations.engine.stubs import make_context

VALID, INVALID, UNREACHABLE = "fake-valid-1", "fake-auth-invalid-1", "fake-unreachable-1"
CONNECTION = Operation.TEST_CONNECTION


def fake(token: str = VALID, account_id: str | None = None) -> FakeAdapter:
    credentials = Credentials({"api_token": token, "webhook_secret": "fake-secret-one"})
    return FakeAdapter(replace(make_context(), credentials=credentials, account_id=account_id))


def connected(account_id: str) -> ConnectionStatus:
    return ConnectionStatus(Result.CONNECTED, account_id=account_id)


def failed(result: Result, reason: ErrorReason) -> ConnectionStatus:
    return ConnectionStatus(result, reason=reason)


@pytest.mark.parametrize(
    ("outcome", "status"),
    [
        (connected("fake-acct-a"), connected("fake-acct-a")),
        (connected("fake-acct-b"), connected("fake-acct-b")),
        (
            engine.ProviderAuthError(provider_code="fake"),
            failed(Result.AUTH_INVALID, ErrorReason.PROVIDER_AUTH_ERROR),
        ),
        (
            engine.ProviderUnavailable(provider_code="fake", reason=ErrorReason.CONNECTION_FAILED),
            failed(Result.UNREACHABLE, ErrorReason.CONNECTION_FAILED),
        ),
        (
            engine.ProviderRateLimited(provider_code="fake"),
            failed(Result.UNREACHABLE, ErrorReason.PROVIDER_RATE_LIMITED),
        ),
    ],
)
def test_AC_ENG_10_fake_connection_outcomes(outcome: Outcome, status: ConnectionStatus) -> None:
    world.script(CONNECTION, outcome)
    assert fake().test_connection() == status
    assert world.operations == [OperationRecord(operation=CONNECTION)]  # a failed call too


@pytest.mark.parametrize("token", [VALID, INVALID, UNREACHABLE])
def test_AC_ENG_10_connection_status_never_contains_credentials(token: str) -> None:
    with capture_logs() as logs:
        status = fake(token).test_connection()
    assert len(logs) == 1
    for text in (repr(status), str(status), json.dumps(asdict(status)), repr(logs)):
        assert token not in text
        assert "fake-secret-one" not in text


@pytest.mark.parametrize("token", [VALID, INVALID, UNREACHABLE])
def test_AC_ENG_11_fake_test_connection_records_no_mutation(token: str) -> None:
    assert fake(token).test_connection() == fake(token).test_connection()
    assert world.operations == [OperationRecord(operation=CONNECTION)] * 2
    assert not any(record.mutating or record.created for record in world.operations)
    assert OperationRecord(operation=Operation.REFUND).mutating


def test_AC_ENG_27_account_id_of_context_does_not_change_the_answer() -> None:
    """It answers with the account of the token, not the stored one: SPEC-04 compares them."""
    expected = fake().test_connection()
    for account_id in ("fake-acct-stored", None):
        adapter = fake(account_id=account_id)
        assert adapter.context.account_id == account_id
        assert adapter.test_connection() == expected != connected("fake-acct-stored")


def test_RF_ENG_05_dev_tokens_without_script() -> None:
    accounts = {fake(token).test_connection().account_id for token in (VALID, "fake-valid-2")}
    assert len(accounts) == 2
    assert all(account and account.startswith("fake-acct-") for account in accounts)
    status = failed(Result.AUTH_INVALID, ErrorReason.PROVIDER_AUTH_ERROR)
    assert fake(INVALID).test_connection() == status
    status = failed(Result.UNREACHABLE, ErrorReason.TIMEOUT)
    assert fake(UNREACHABLE).test_connection() == status


def test_RF_ENG_05_world_reset() -> None:
    """Scripts run in order and once, for any instance; ``reset`` drops what is left."""
    unscripted = fake().test_connection()
    for name in ("a", "b", "c"):
        world.script(CONNECTION, connected(f"fake-acct-{name}"))
    assert fake().test_connection() == connected("fake-acct-a")
    assert fake().test_connection() == connected("fake-acct-b")
    world.reset()
    assert world.operations == []
    assert fake().test_connection() == unscripted


def test_RF_ENG_05_fake_loads_from_settings(settings: LazySettings) -> None:
    settings.INTEGRATIONS_PROVIDERS = ("apps.integrations.providers.fake.adapter.FakeAdapter",)
    with registry_override():
        loading.load_providers()
        assert engine.get_registry().get("fake") is FakeAdapter
