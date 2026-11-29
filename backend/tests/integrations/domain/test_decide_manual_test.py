"""``decide_manual_test``: a connection test on demand (design.md §4.2, §4.4, RN-INT-10, RN-INT-21).

Pure: no database. One case per row of the table of design.md §4.2, column ``decide_manual_test``:
it always applies a state; ``error`` is the ``409`` the service raises after closing its
transaction, so the state stays written (AC-INT-36, AC-INT-45). ``None`` in ``account_id`` or
``account_unconfirmed`` means "unchanged".
"""

from __future__ import annotations

import pytest

from apps.integrations.domain.connection import (
    Apply,
    AuthInvalid,
    Connected,
    IntegrationConnectionStatus,
    Raised,
    RaisedKind,
    Unreachable,
    account_taken_on_manual_test,
    decide_manual_test,
)
from apps.integrations.domain.errors import RejectCode

CONNECTED = IntegrationConnectionStatus.CONNECTED
ERROR = IntegrationConnectionStatus.CONNECTION_ERROR
INVALID = IntegrationConnectionStatus.CREDENTIALS_INVALID


@pytest.mark.parametrize("known", [None, "X"], ids=["no-account", "known-account"])
@pytest.mark.parametrize(
    ("outcome", "expected"),
    [
        # CONNECTED with a free or the same account: connected (and confirmed, Q-430 a)).
        (Connected("X"), Apply(CONNECTED, account_id="X", account_unconfirmed=False)),
        # AUTH_INVALID: credentials_invalid, the mark untouched.
        (AuthInvalid("provider_auth_error"), Apply(INVALID, reason="provider_auth_error")),
        # UNREACHABLE (down, 429, timeout): connection_error with its reason.
        (Unreachable("provider_unavailable"), Apply(ERROR, reason="provider_unavailable")),
        (Unreachable("provider_rate_limited"), Apply(ERROR, reason="provider_rate_limited")),
        (Unreachable("timeout"), Apply(ERROR, reason="timeout")),
        # Any other error of the taxonomy: connection_error with that reason (Q-425).
        (
            Raised(RaisedKind.VALIDATION, "provider_validation"),
            Apply(ERROR, reason="provider_validation"),
        ),
        (
            Raised(RaisedKind.REJECTED, "provider_rejected"),
            Apply(ERROR, reason="provider_rejected"),
        ),
        (
            Raised(RaisedKind.NOT_FOUND, "provider_not_found"),
            Apply(ERROR, reason="provider_not_found"),
        ),
        (Raised(RaisedKind.UNKNOWN, "provider_unknown"), Apply(ERROR, reason="provider_unknown")),
    ],
    ids=str,
)
def test_AC_INT_13_manual_outcomes(
    outcome: Connected | AuthInvalid | Unreachable | Raised, expected: Apply, known: str | None
) -> None:
    decision = decide_manual_test(outcome, known)

    assert decision == expected
    assert decision.error is None
    # Every failure carries its normalized reason; only CONNECTED has none.
    assert (decision.connection_status is CONNECTED) is (decision.reason is None)


def test_AC_INT_36_manual_connected_without_known_account_sets_it() -> None:
    assert decide_manual_test(Connected("A"), None) == Apply(
        CONNECTED, account_id="A", account_unconfirmed=False
    )


def test_AC_INT_36_account_taken_applies_error_without_the_account() -> None:
    """The unique index says the account is taken: connection_error, no account, then 409."""
    decision = account_taken_on_manual_test()

    assert decision == Apply(
        ERROR, reason="account_already_connected", error=RejectCode.ACCOUNT_ALREADY_CONNECTED
    )
    assert decision.account_id is None
    assert decision.account_unconfirmed is None


def test_AC_INT_45_manual_other_account_keeps_unconfirmed() -> None:
    decision = decide_manual_test(Connected("Y"), "X")

    # connection_error with the reason of "another account"; the account X and its mark unchanged.
    assert decision == Apply(ERROR, reason="account_mismatch", error=RejectCode.ACCOUNT_MISMATCH)
    assert decision.account_id is None
    assert decision.account_unconfirmed is None


def test_AC_INT_45_manual_same_account_confirms_it() -> None:
    """Only a test returning the known account clears ``account_unconfirmed`` (Q-430 a))."""
    decision = decide_manual_test(Connected("X"), "X")

    assert decision.connection_status is CONNECTED
    assert decision.account_unconfirmed is False


@pytest.mark.parametrize(
    "outcome",
    [AuthInvalid("provider_auth_error"), Unreachable("timeout"), Raised(RaisedKind.UNKNOWN, "u")],
    ids=["auth", "unreachable", "unknown"],
)
def test_AC_INT_45_a_failed_manual_test_never_touches_the_mark(
    outcome: AuthInvalid | Unreachable | Raised,
) -> None:
    assert decide_manual_test(outcome, "X").account_unconfirmed is None


def test_RN_INT_10_malformed_inputs_are_refused() -> None:
    with pytest.raises(ValueError, match="known_account"):
        decide_manual_test(Connected("A"), "")
    with pytest.raises(TypeError):
        decide_manual_test(object(), None)  # type: ignore[arg-type]
