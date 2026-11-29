"""The state machines of SPEC-04 (spec §10, RN-INT-18, Q-408, Q-413 a), Q-429). Pure: no Django.

Each ``decide_*_event`` answers the state an entity goes to, or raises ``InvalidTransition`` with
the entity, its state and the event; the service then emits ``transition.rejected`` outside its
transaction and answers ``409 invalid_transition`` (design.md §3.3). What also depends on other
rows (a name free among the active ones, Q-426; no ``pending`` charges, RN-INT-24; the same
account, Q-427) or on the provider (RN-INT-22) is the service's.

**Integration** (activity, Q-408). ``disconnected`` is "inactive, without credentials":

- ``deactivate``: active → inactive;
- ``reactivate``: inactive → active. A disconnected one needs a new credential set: the plain event
  raises ``CredentialsRequired`` (``400 validation_error`` on ``credentials``, design.md §6.2), not
  ``InvalidTransition``;
- ``reactivate_with_credentials``: disconnected → active (RN-INT-22, Q-427); on one that is not
  disconnected it is an invalid transition (design.md §4.3);
- ``disconnect``: active or inactive → disconnected;
- ``replace_credentials`` and ``test_connection``: active or inactive, no change of state; on a
  disconnected one, invalid.

**Branch link** (Q-429) and **cash register** (Q-413 a)): active ↔ inactive, the same row.
Reactivating an active one or deactivating an inactive one is invalid. Reactivating does not require
the integration nor the ``Branch`` to be active (Q-431 b) restricts creation only).
"""

from __future__ import annotations

from enum import StrEnum


class IntegrationStatus(StrEnum):
    """Activity status of an integration (Q-408); the values of ``integration_status_valid``."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    DISCONNECTED = "disconnected"


class IntegrationEvent(StrEnum):
    DEACTIVATE = "deactivate"
    REACTIVATE = "reactivate"
    REACTIVATE_WITH_CREDENTIALS = "reactivate_with_credentials"
    DISCONNECT = "disconnect"
    REPLACE_CREDENTIALS = "replace_credentials"
    TEST_CONNECTION = "test_connection"


class ActivityEvent(StrEnum):
    """The events of a branch link and of a cash register."""

    DEACTIVATE = "deactivate"
    REACTIVATE = "reactivate"


class Entity(StrEnum):
    """The ``entity`` of ``transition.rejected`` (design.md §6.4)."""

    INTEGRATION = "integration"
    BRANCH_LINK = "branch_link"
    CASH_REGISTER = "cash_register"


class InvalidTransition(Exception):  # noqa: N818 - the name tasks.md fixes, as in SPEC-02
    """An event the entity does not admit from its state (RN-INT-18): no ids, no input."""

    def __init__(self, entity: Entity, status: str, event: str) -> None:
        self.entity = entity
        self.status = status
        self.event = event
        super().__init__(f"{entity.value}: {event} is not admitted when {status}")


class CredentialsRequired(Exception):  # noqa: N818 - a rule of the spec, not a failure
    """Reactivating a disconnected integration needs a new credential set (spec §10, RN-INT-22)."""

    def __init__(self) -> None:
        super().__init__("a disconnected integration is reactivated with a new credential set")


_ACTIVE = IntegrationStatus.ACTIVE
_INACTIVE = IntegrationStatus.INACTIVE
_DISCONNECTED = IntegrationStatus.DISCONNECTED
_E = IntegrationEvent

# (from, event) -> to. Anything else is invalid; the one exception is CredentialsRequired below.
_INTEGRATION: dict[tuple[IntegrationStatus, IntegrationEvent], IntegrationStatus] = {
    (_ACTIVE, _E.DEACTIVATE): _INACTIVE,
    (_INACTIVE, _E.REACTIVATE): _ACTIVE,
    (_DISCONNECTED, _E.REACTIVATE_WITH_CREDENTIALS): _ACTIVE,
    (_ACTIVE, _E.DISCONNECT): _DISCONNECTED,
    (_INACTIVE, _E.DISCONNECT): _DISCONNECTED,
    (_ACTIVE, _E.REPLACE_CREDENTIALS): _ACTIVE,
    (_INACTIVE, _E.REPLACE_CREDENTIALS): _INACTIVE,
    (_ACTIVE, _E.TEST_CONNECTION): _ACTIVE,
    (_INACTIVE, _E.TEST_CONNECTION): _INACTIVE,
}


def decide_integration_event(
    status: IntegrationStatus | str, event: IntegrationEvent | str
) -> IntegrationStatus:
    """The activity status after ``event``; ``InvalidTransition`` or ``CredentialsRequired``."""
    current, happening = IntegrationStatus(status), IntegrationEvent(event)
    if current is _DISCONNECTED and happening is _E.REACTIVATE:
        raise CredentialsRequired
    target = _INTEGRATION.get((current, happening))
    if target is None:
        raise InvalidTransition(Entity.INTEGRATION, current.value, happening.value)
    return target


def _decide_activity(entity: Entity, is_active: bool, event: ActivityEvent | str) -> bool:
    if not isinstance(is_active, bool):
        raise TypeError("is_active must be a bool")
    happening = ActivityEvent(event)
    wants_active = happening is ActivityEvent.REACTIVATE
    if is_active is wants_active:
        raise InvalidTransition(entity, "active" if is_active else "inactive", happening.value)
    return wants_active


def decide_link_event(is_active: bool, event: ActivityEvent | str) -> bool:
    """The link's ``is_active`` after ``event`` (Q-429); ``InvalidTransition`` otherwise."""
    return _decide_activity(Entity.BRANCH_LINK, is_active, event)


def decide_cash_register_event(is_active: bool, event: ActivityEvent | str) -> bool:
    """The register's ``is_active`` after ``event`` (Q-413 a)); ``InvalidTransition`` otherwise."""
    return _decide_activity(Entity.CASH_REGISTER, is_active, event)
