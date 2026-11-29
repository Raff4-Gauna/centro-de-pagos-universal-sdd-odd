"""What a connection test decides (design.md §4.2, RN-INT-10, 19, 21, 22, Q-423, Q-425, Q-430 a)).

Pure: no Django, no engine. The ``Outcome`` types are this module's own: translating the engine's
``ConnectionStatus`` and errors into them is the services' (T-INT-24, T-INT-28).

- ``decide_save(outcome, known_account)``: the test of a create, a replacement or the reactivation
  of a disconnected integration (RN-INT-22). ``Save`` writes the set with that state; ``Reject``
  writes nothing (the previous set and state stay).
- ``decide_manual_test(outcome, known_account)``: a test on demand (RN-INT-10). Always ``Apply``:
  the state is written, and ``error`` is the ``409`` raised after the transaction closes, so the
  rollback does not take the state (``account_mismatch``, ``account_already_connected``).

``known_account`` is the account the integration already has (``None`` if it never had one). The
account is never changed once known (Q-427): ``account_id`` in a decision is the value to store,
and ``None`` means "leave it as it is". ``account_unconfirmed`` (Q-430 a)) is set only by
``decide_save`` when a set is saved without a test that confirmed the known account, and cleared
only by a test that returns that same account. "Account already taken" is not decided here: the
unique index finds it on write (``ACCOUNT_TAKEN_ON_SAVE``, ``account_taken_on_manual_test``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from apps.integrations.domain.errors import AccountReason, ConnectionTestFailedReason, RejectCode


class IntegrationConnectionStatus(StrEnum):
    """Last connection check (RN-INT-21, Q-406): ``integration_connection_status_valid``."""

    UNVERIFIED = "unverified"
    CONNECTED = "connected"
    CONNECTION_ERROR = "connection_error"
    CREDENTIALS_INVALID = "credentials_invalid"


class RaisedKind(StrEnum):
    """The engine's exceptions a test can raise (RF-ENG-07)."""

    VALIDATION = "validation"
    REJECTED = "rejected"
    NOT_FOUND = "not_found"
    UNKNOWN = "unknown"


def _text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{what} must be non-empty text")
    return value


@dataclass(frozen=True, slots=True)
class Connected:
    account_id: str

    def __post_init__(self) -> None:
        _text(self.account_id, "account_id")


@dataclass(frozen=True, slots=True)
class AuthInvalid:
    reason: str

    def __post_init__(self) -> None:
        _text(self.reason, "reason")


@dataclass(frozen=True, slots=True)
class Unreachable:
    reason: str

    def __post_init__(self) -> None:
        _text(self.reason, "reason")


@dataclass(frozen=True, slots=True)
class Raised:
    kind: RaisedKind
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.kind, RaisedKind):
            raise TypeError("kind must be a RaisedKind")
        _text(self.reason, "reason")


Outcome = Connected | AuthInvalid | Unreachable | Raised

_STATUS = IntegrationConnectionStatus


@dataclass(frozen=True, slots=True)
class Save:
    connection_status: IntegrationConnectionStatus
    reason: str | None = None
    account_id: str | None = None  # None: leave the stored account as it is
    account_unconfirmed: bool = False


@dataclass(frozen=True, slots=True)
class Reject:
    code: RejectCode
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class Apply:
    connection_status: IntegrationConnectionStatus
    reason: str | None = None
    account_id: str | None = None  # None: leave the stored account as it is
    account_unconfirmed: bool | None = None  # None: leave the mark as it is
    error: RejectCode | None = None  # raised after the transaction, the state already written


# Raised(validation | rejected | not_found) on save: connection_test_failed, this reason (Q-425).
_SAVE_REJECTS = {
    RaisedKind.VALIDATION: ConnectionTestFailedReason.PROVIDER_VALIDATION,
    RaisedKind.REJECTED: ConnectionTestFailedReason.PROVIDER_REJECTED,
    RaisedKind.NOT_FOUND: ConnectionTestFailedReason.PROVIDER_NOT_FOUND,
}

# What the services do when the unique index says the account is taken (design.md §4.2).
ACCOUNT_TAKEN_ON_SAVE = Reject(RejectCode.ACCOUNT_ALREADY_CONNECTED)


def account_taken_on_manual_test() -> Apply:
    """``connection_error`` without the account, then ``409 account_already_connected``."""
    return Apply(
        _STATUS.CONNECTION_ERROR,
        reason=AccountReason.ACCOUNT_ALREADY_CONNECTED.value,
        error=RejectCode.ACCOUNT_ALREADY_CONNECTED,
    )


def _check_known(known_account: str | None) -> None:
    if known_account is not None:
        _text(known_account, "known_account")


def decide_save(outcome: Outcome, known_account: str | None) -> Save | Reject:
    """The test of a create, a replacement or a reactivation (RN-INT-22, table of §4.2)."""
    _check_known(known_account)
    match outcome:
        case Connected(account_id=account):
            if known_account is not None and account != known_account:
                return Reject(RejectCode.ACCOUNT_MISMATCH)  # RN-INT-19, Q-427
            return Save(_STATUS.CONNECTED, account_id=account, account_unconfirmed=False)
        case AuthInvalid():
            return Reject(
                RejectCode.CONNECTION_TEST_FAILED, ConnectionTestFailedReason.AUTH_INVALID.value
            )
        case Raised(kind=kind) if kind in _SAVE_REJECTS:
            return Reject(RejectCode.CONNECTION_TEST_FAILED, _SAVE_REJECTS[kind].value)
        case Unreachable(reason=reason) | Raised(reason=reason):
            # Saved: with a known account, unconfirmed until a test returns it (Q-430 a)).
            return Save(
                _STATUS.CONNECTION_ERROR,
                reason=reason,
                account_unconfirmed=known_account is not None,
            )
    raise TypeError("outcome must be Connected, AuthInvalid, Unreachable or Raised")


def decide_manual_test(outcome: Outcome, known_account: str | None) -> Apply:
    """A test on demand (RN-INT-10, RN-INT-21, table of §4.2): always applied."""
    _check_known(known_account)
    match outcome:
        case Connected(account_id=account):
            if known_account is not None and account != known_account:
                # Q-430 a): the account and its mark do not change; the 409 comes after.
                return Apply(
                    _STATUS.CONNECTION_ERROR,
                    reason=AccountReason.ACCOUNT_MISMATCH.value,
                    error=RejectCode.ACCOUNT_MISMATCH,
                )
            return Apply(_STATUS.CONNECTED, account_id=account, account_unconfirmed=False)
        case AuthInvalid(reason=reason):
            return Apply(_STATUS.CREDENTIALS_INVALID, reason=reason)
        case Unreachable(reason=reason) | Raised(reason=reason):
            return Apply(_STATUS.CONNECTION_ERROR, reason=reason)
    raise TypeError("outcome must be Connected, AuthInvalid, Unreachable or Raised")
