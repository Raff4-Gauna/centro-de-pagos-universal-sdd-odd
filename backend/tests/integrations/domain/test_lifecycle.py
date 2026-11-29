"""The state machines of SPEC-04 (``domain/lifecycle.py``): spec §10, RN-INT-18. No database.

The tables of ``spec.sdd.md`` 1.0.0 §10 are transcribed below: ``VALID`` lists every admitted
(state, event) with its target, and every other pair of the full product is invalid. The pairs the
spec names as invalid are listed apart (``SPEC_INVALID``) so that each has its own case.
"""

from __future__ import annotations

import itertools

import pytest

from apps.integrations.domain.lifecycle import (
    ActivityEvent,
    CredentialsRequired,
    Entity,
    IntegrationEvent,
    IntegrationStatus,
    InvalidTransition,
    decide_cash_register_event,
    decide_integration_event,
    decide_link_event,
)
from apps.integrations.models import Integration

ACTIVE, INACTIVE, DISCONNECTED = "active", "inactive", "disconnected"

# spec.sdd.md 1.0.0 §10, "Integración — actividad" (and design.md §4.3 for the two reactivations).
VALID = {
    (ACTIVE, "deactivate"): INACTIVE,
    (INACTIVE, "reactivate"): ACTIVE,
    (DISCONNECTED, "reactivate_with_credentials"): ACTIVE,
    (ACTIVE, "disconnect"): DISCONNECTED,
    (INACTIVE, "disconnect"): DISCONNECTED,
    (ACTIVE, "replace_credentials"): ACTIVE,
    (INACTIVE, "replace_credentials"): INACTIVE,
    (ACTIVE, "test_connection"): ACTIVE,
    (INACTIVE, "test_connection"): INACTIVE,
}
# Reactivating a disconnected integration without a new set: a validation error, not a transition.
NEEDS_CREDENTIALS = (DISCONNECTED, "reactivate")
# The invalid ones §10 names one by one, plus reactivating with a set what is not disconnected.
SPEC_INVALID = [
    (INACTIVE, "deactivate"),  # desactivar una inactiva
    (DISCONNECTED, "deactivate"),  # desactivar una desconectada
    (ACTIVE, "reactivate"),  # reactivar una activa
    (DISCONNECTED, "disconnect"),  # desconectar una ya desconectada
    (DISCONNECTED, "replace_credentials"),  # reemplazar credenciales de una desconectada
    (DISCONNECTED, "test_connection"),  # probar la conexión de una desconectada
    (ACTIVE, "reactivate_with_credentials"),  # design.md §4.3
    (INACTIVE, "reactivate_with_credentials"),  # design.md §4.3
]
EVERY_PAIR = list(itertools.product(IntegrationStatus, IntegrationEvent))


@pytest.mark.parametrize(("status", "event"), SPEC_INVALID, ids=lambda value: str(value))
def test_AC_INT_25_invalid_integration_transitions(status: str, event: str) -> None:
    with pytest.raises(InvalidTransition) as raised:
        decide_integration_event(status, event)

    assert (raised.value.entity, raised.value.status, raised.value.event) == (
        Entity.INTEGRATION,
        status,
        event,
    )


@pytest.mark.parametrize(("pair", "target"), VALID.items(), ids=str)
def test_RN_INT_18_valid_integration_transitions(pair: tuple[str, str], target: str) -> None:
    assert decide_integration_event(*pair) == target
    assert decide_integration_event(IntegrationStatus(pair[0]), IntegrationEvent(pair[1])) is (
        IntegrationStatus(target)
    )


def test_RN_INT_18_every_other_pair_is_invalid() -> None:
    """The full product: what is not in VALID nor NEEDS_CREDENTIALS is exactly SPEC_INVALID."""
    invalid = []
    for status, event in EVERY_PAIR:
        pair = (status.value, event.value)
        if pair in VALID or pair == NEEDS_CREDENTIALS:
            continue
        with pytest.raises(InvalidTransition):
            decide_integration_event(status, event)
        invalid.append(pair)

    assert sorted(invalid) == sorted(SPEC_INVALID)


def test_RN_INT_22_reactivating_a_disconnected_one_needs_credentials() -> None:
    with pytest.raises(CredentialsRequired):
        decide_integration_event(*NEEDS_CREDENTIALS)

    assert decide_integration_event(DISCONNECTED, "reactivate_with_credentials") == ACTIVE


@pytest.mark.parametrize(("status", "event"), [("archived", "deactivate"), (ACTIVE, "delete")])
def test_RN_INT_18_unknown_state_or_event_is_refused(status: str, event: str) -> None:
    with pytest.raises(ValueError, match="is not a valid"):
        decide_integration_event(status, event)


def test_RN_INT_18_invalid_transition_names_no_ids() -> None:
    with pytest.raises(InvalidTransition) as raised:
        decide_integration_event(ACTIVE, "reactivate")

    assert str(raised.value) == "integration: reactivate is not admitted when active"


def test_RN_INT_18_the_model_uses_the_domain_status() -> None:
    field = Integration._meta.get_field("status")

    assert field.default == IntegrationStatus.ACTIVE.value
    assert {member.value for member in IntegrationStatus} == {ACTIVE, INACTIVE, DISCONNECTED}


# --- Branch link (Q-429) and cash register (Q-413 a)) ---

DECIDERS = [
    pytest.param(decide_link_event, Entity.BRANCH_LINK, id="branch_link"),
    pytest.param(decide_cash_register_event, Entity.CASH_REGISTER, id="cash_register"),
]


@pytest.mark.parametrize(("decide", "entity"), DECIDERS)
def test_RN_INT_18_activity_transitions(decide: object, entity: Entity) -> None:
    assert decide(True, "deactivate") is False  # type: ignore[operator]
    assert decide(False, ActivityEvent.REACTIVATE) is True  # type: ignore[operator]
    with pytest.raises(InvalidTransition) as raised:
        decide(False, "deactivate")  # type: ignore[operator]
    assert (raised.value.entity, raised.value.status, raised.value.event) == (
        entity,
        INACTIVE,
        "deactivate",
    )


def test_AC_INT_43_link_reactivate_active_is_invalid() -> None:
    with pytest.raises(InvalidTransition) as raised:
        decide_link_event(True, "reactivate")

    assert (raised.value.entity, raised.value.status, raised.value.event) == (
        Entity.BRANCH_LINK,
        ACTIVE,
        "reactivate",
    )
    # The same link goes back to active from inactive (Q-429): reactivated, never created again.
    assert decide_link_event(False, "reactivate") is True


@pytest.mark.parametrize(("decide", "entity"), DECIDERS)
@pytest.mark.parametrize("is_active", ["true", 1, None])
def test_RN_INT_18_activity_needs_a_bool(decide: object, entity: Entity, is_active: object) -> None:
    with pytest.raises(TypeError):
        decide(is_active, "deactivate")  # type: ignore[operator]
