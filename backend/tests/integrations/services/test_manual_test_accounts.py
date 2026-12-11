"""The account a connection test on demand returns (``services/test_connection.py``; T-INT-28).

RN-INT-19 on the real database (design.md §4.2, §4.4): without a known account, a test that
returns a free one stores it and the integration is ``connected`` (AC-INT-36); one already
connected elsewhere (another organization or the same) is not stored, the integration is left in
``connection_error`` with ``account_already_connected`` and the ``409`` says nothing of where
(Q-403). With a known account left unconfirmed (Q-430 a)), another account is ``409
account_mismatch`` with ``connection_error`` and the account unchanged, still unconfirmed; the
same account confirms it (AC-INT-45). In both ``409`` the state is written before the error is
raised, so the rollback does not take it. Whether a new charge may use the integration is
``get_usable_integration`` (T-INT-35): here, the stored account and its mark. Values are synthetic.
"""

from __future__ import annotations

from typing import Any

import pytest

from apps.common.audit.sinks import RecordingSink
from apps.integrations.engine import ErrorReason, ProviderUnknown
from apps.integrations.errors import AccountAlreadyConnected, AccountMismatch
from apps.integrations.providers.fake.world import world
from tests.integrations.services.test_manual_connection_test import (
    CHANGED,
    CONNECTION,
    NAME,
    admin_of,
    connected,
    fake_registered,
    no_cached_loggers,
    recorded,
    run,
    stored,
    unreachable,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import new_org

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

X, Y = "fake-acct-x", "fake-acct-y"
# Saved by a create with UNREACHABLE: no known account (AC-INT-36).
SAVED_UNREACHABLE: dict[str, Any] = {
    "connection_status": "connection_error",
    "connection_reason": "timeout",
}
# A replacement saved with UNREACHABLE over the known account X (AC-INT-45, Q-430 a)).
UNCONFIRMED: dict[str, Any] = {**SAVED_UNREACHABLE, "account_id": X, "account_unconfirmed": True}


# --- AC-INT-36 ---


def test_AC_INT_36_unknown_account_then_connected_free(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME, **SAVED_UNREACHABLE)
    world.script(CONNECTION, connected(X))
    run(admin_of(organization), integration)

    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == ("connected", None)
    assert (row.account_id, row.account_unconfirmed) == (X, False)
    [event] = recorded.events
    assert event.action == CHANGED
    assert (event.metadata["from_status"], event.metadata["to_status"]) == (
        "connection_error",
        "connected",
    )


@pytest.mark.parametrize("holder", ["other_organization", "same_organization"])
def test_AC_INT_36_account_already_connected_persists_error(
    holder: str, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    holder_org = new_org("B") if holder == "other_organization" else organization
    holding = new_integration(holder_org, "Cuenta B", account_id=X, connection_status="connected")
    integration = new_integration(organization, NAME, **SAVED_UNREACHABLE)
    world.script(CONNECTION, connected(X))
    with pytest.raises(AccountAlreadyConnected) as raised:
        run(admin_of(organization), integration)

    # Constant body: never the organization, the integration nor the account (Q-403).
    text = f"{raised.value.detail!r} {raised.value.get_codes()!r}"
    assert all(value not in text for value in (X, str(holding.pk), str(holder_org.pk)))
    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == (
        "connection_error",
        "account_already_connected",
    )
    assert (row.account_id, row.account_unconfirmed) == (None, False)
    assert row.connection_checked_at != integration.connection_checked_at
    assert stored(holding).account_id == X
    assert recorded.events == []  # connection_error before and after: no change of status


def test_AC_INT_36_taken_account_from_another_status_emits_change(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    new_integration(new_org("B"), "Cuenta B", account_id=X, connection_status="connected")
    integration = new_integration(organization, NAME)  # unverified
    world.script(CONNECTION, connected(X))
    with pytest.raises(AccountAlreadyConnected):
        run(admin_of(organization), integration)

    assert stored(integration).connection_status == "connection_error"
    [event] = recorded.events
    assert event.metadata["to_status"] == "connection_error"
    assert event.metadata["reason"] == "account_already_connected"
    assert X not in repr(event)


# --- AC-INT-45 ---


@pytest.mark.parametrize(
    "outcome",
    [connected(Y), unreachable(ErrorReason.TIMEOUT), ProviderUnknown(provider_code="fake")],
    ids=["other_account", "unreachable", "unknown"],
)
def test_AC_INT_45_other_account_keeps_unconfirmed(outcome: Any, recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME, **UNCONFIRMED)
    world.script(CONNECTION, outcome)
    if outcome == connected(Y):
        with pytest.raises(AccountMismatch):
            run(admin_of(organization), integration)
        reason = "account_mismatch"
    else:
        run(admin_of(organization), integration)
        reason = outcome.reason.value

    # Persisted although the answer is an error (design.md §4.2): the account stays unconfirmed.
    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == ("connection_error", reason)
    assert (row.account_id, row.account_unconfirmed) == (X, True)
    assert recorded.events == []


def test_AC_INT_45_same_account_confirms(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME, **UNCONFIRMED)
    ctx = admin_of(organization)
    world.script(CONNECTION, connected(Y))
    with pytest.raises(AccountMismatch):
        run(ctx, integration)
    world.script(CONNECTION, connected(X))
    result = run(ctx, integration)

    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == ("connected", None)
    assert (row.account_id, row.account_unconfirmed) == (X, False)
    assert (result.account_id, result.account_unconfirmed) == (X, False)
    [event] = recorded.events
    assert (event.metadata["from_status"], event.metadata["to_status"]) == (
        "connection_error",
        "connected",
    )
