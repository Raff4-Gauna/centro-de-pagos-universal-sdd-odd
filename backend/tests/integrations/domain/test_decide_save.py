"""``decide_save``: the test of a create, a replacement or a reactivation (§4.2, RN-INT-22).

Pure: no database. One test per row of the table of design.md §4.2, column ``decide_save``, named
by the AC it decides. ``X`` is the account the integration already knows; ``A`` and ``Y`` the one
the test returns. The services (T-INT-24, T-INT-28) translate the engine's results into these
outcomes and write what the decision says.
"""

from __future__ import annotations

import pytest

from apps.integrations.domain.connection import (
    ACCOUNT_TAKEN_ON_SAVE,
    AuthInvalid,
    Connected,
    IntegrationConnectionStatus,
    Raised,
    RaisedKind,
    Reject,
    Save,
    Unreachable,
    decide_save,
)
from apps.integrations.domain.errors import RejectCode
from apps.integrations.models import Integration

CONNECTED = IntegrationConnectionStatus.CONNECTED
ERROR = IntegrationConnectionStatus.CONNECTION_ERROR
FAILED = RejectCode.CONNECTION_TEST_FAILED


# --- Create: nothing known yet (AC-INT-31) ---


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (AuthInvalid("provider_auth_error"), "auth_invalid"),
        (Raised(RaisedKind.VALIDATION, "provider_validation"), "provider_validation"),
        (Raised(RaisedKind.REJECTED, "provider_rejected"), "provider_rejected"),
        (Raised(RaisedKind.NOT_FOUND, "provider_not_found"), "provider_not_found"),
    ],
    ids=["auth-invalid", "validation", "rejected", "not-found"],
)
@pytest.mark.parametrize("known", [None, "X"], ids=["create", "replace"])
def test_AC_INT_31_rejected_by_the_test_saves_nothing(
    outcome: AuthInvalid | Raised, reason: str, known: str | None
) -> None:
    assert decide_save(outcome, known) == Reject(FAILED, reason)


@pytest.mark.parametrize(
    "outcome",
    [
        Unreachable("provider_unavailable"),
        Unreachable("timeout"),
        Raised(RaisedKind.UNKNOWN, "provider_unknown"),
    ],
    ids=["unavailable", "timeout", "unknown"],
)
def test_AC_INT_31_unreachable_on_create_saves_with_connection_error(
    outcome: Unreachable | Raised,
) -> None:
    # Saved, but the account is unknown: not usable for new charges until a test (Q-423).
    assert decide_save(outcome, None) == Save(
        ERROR, reason=outcome.reason, account_id=None, account_unconfirmed=False
    )


def test_AC_INT_31_connected_on_create_saves_connected() -> None:
    assert decide_save(Connected("A"), None) == Save(
        CONNECTED, account_id="A", account_unconfirmed=False
    )


def test_AC_INT_36_connected_without_known_account_sets_it() -> None:
    """A replacement or reactivation of one that never had an account learns it (Q-423)."""
    decision = decide_save(Connected("A"), None)

    assert isinstance(decision, Save)
    assert decision.account_id == "A"
    assert decision.connection_status is CONNECTED
    # Whether A is already taken is the unique index's: the service then rejects (§4.2).
    assert Reject(RejectCode.ACCOUNT_ALREADY_CONNECTED) == ACCOUNT_TAKEN_ON_SAVE


# --- Replace and reactivate: an account is known ---


def test_AC_INT_37_other_account_on_replace_rejects() -> None:
    assert decide_save(Connected("Y"), "X") == Reject(RejectCode.ACCOUNT_MISMATCH)
    # The same account is accepted, and confirms it.
    assert decide_save(Connected("X"), "X") == Save(
        CONNECTED, account_id="X", account_unconfirmed=False
    )


def test_AC_INT_42_other_account_on_reactivate_rejects() -> None:
    """Reactivating a disconnected one with its known account (Q-427): the same criterion."""
    assert decide_save(Connected("Y"), "X") == Reject(RejectCode.ACCOUNT_MISMATCH)
    assert decide_save(Connected("X"), "X") == Save(CONNECTED, account_id="X")


@pytest.mark.parametrize(
    "outcome",
    [Unreachable("provider_rate_limited"), Raised(RaisedKind.UNKNOWN, "provider_unknown")],
    ids=["unreachable", "unknown"],
)
def test_AC_INT_45_unreachable_with_known_account_marks_unconfirmed(
    outcome: Unreachable | Raised,
) -> None:
    decision = decide_save(outcome, "X")

    # Saved with connection_error; the account stays (None: unchanged), unconfirmed (Q-430 a)).
    assert decision == Save(ERROR, reason=outcome.reason, account_id=None, account_unconfirmed=True)


# --- Every decision is one the model accepts ---


@pytest.mark.parametrize("known", [None, "X"])
@pytest.mark.parametrize(
    "outcome",
    [
        Connected("X"),
        Connected("Y"),
        AuthInvalid("provider_auth_error"),
        Unreachable("timeout"),
        *(Raised(kind, f"provider_{kind}") for kind in RaisedKind),
    ],
    ids=str,
)
def test_RN_INT_21_saved_states_meet_the_constraints(
    outcome: Connected | AuthInvalid | Unreachable | Raised, known: str | None
) -> None:
    """``integration_reason_coherent`` and ``integration_unconfirmed_coherent`` hold for a Save."""
    decision = decide_save(outcome, known)
    if isinstance(decision, Reject):
        assert decision.code in set(RejectCode)
        return
    statuses_without_reason = {"unverified", "connected"}
    assert (decision.connection_status in statuses_without_reason) is (decision.reason is None)
    stored_account = decision.account_id or known
    if decision.account_unconfirmed:
        assert stored_account is not None
        assert decision.connection_status is not CONNECTED
    if decision.connection_status is CONNECTED:
        assert stored_account is not None
    # The model's status values are these very ones (the enum lives in the domain).
    assert Integration._meta.get_field("connection_status").default == "unverified"
    assert decision.connection_status in set(IntegrationConnectionStatus)


@pytest.mark.parametrize(
    "bad",
    [
        lambda: Connected(""),
        lambda: AuthInvalid(""),
        lambda: Unreachable(None),  # type: ignore[arg-type]
        lambda: Raised("unknown", "x"),  # type: ignore[arg-type]
        lambda: decide_save(Connected("A"), ""),
        lambda: decide_save("connected", None),  # type: ignore[arg-type]
    ],
    ids=["empty-account", "empty-reason", "no-reason", "kind-text", "empty-known", "not-outcome"],
)
def test_RN_INT_22_malformed_inputs_are_refused(bad: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        bad()  # type: ignore[operator]
