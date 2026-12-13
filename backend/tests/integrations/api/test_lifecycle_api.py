"""``POST /api/integrations/{id}/deactivate/``, ``…/reactivate/`` and ``…/disconnect/`` (T-INT-33).

RF-INT-06: owner and admin deactivate, reactivate an inactive one and disconnect, each with its
event and the ``200 Integration`` as they read it (design.md §6.1). AC-INT-25: a transition the
state does not admit is ``409 invalid_transition`` with ``transition.rejected`` and no change.
AC-INT-33: disconnecting deletes the set and keeps the account; with ``pending`` charges it is
``409 pending_charges`` and nothing changes; a disconnected one without a new set is ``400``
``credentials``: ``required`` (the new set is T-INT-34); ``DELETE`` is ``405`` and the row stays.
``management.disconnect_blocked_reason`` says ``pending_charges`` while the charges port reports
some. AC-INT-10 (``404``), AC-INT-11 (``403``) and AC-INT-17 (``organization_suspended``) leave the
integration as it was and audit nothing. No route calls the provider. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client, override_settings

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.identity.models import User
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_webhook_key_regenerate import (
    member,
    no_cached_loggers,
    recorded,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import (
    DISCONNECTED,
    INACTIVE,
    new_integration,
)
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["no_cached_loggers", "recorded"]

DEACTIVATE, REACTIVATE, DISCONNECT = "deactivate", "reactivate", "disconnect"
# Each action and a state that admits it.
ADMITTED = [(DEACTIVATE, {}), (REACTIVATE, INACTIVE), (DISCONNECT, {})]
ADMITTED_IDS = [DEACTIVATE, REACTIVATE, DISCONNECT]
PENDING_PORT = "tests.integrations.api.test_lifecycle_api.PendingChargesFake"
_A = IntegrationsAuditAction


class PendingChargesFake:
    """A charges module with a ``pending`` charge on every integration."""

    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> bool:
        return True


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def post(client: Client, user: User, organization_id: Any, integration_id: Any, action: str) -> Any:
    path = f"/api/integrations/{integration_id}/{action}/"
    # No body at all: ``client.post`` without data still sends an empty multipart one (``415``).
    return client.generic("POST", path, headers=as_member(user, organization_id))


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def has_set(integration: Integration) -> bool:
    return CredentialSet.objects.unscoped(PLATFORM).filter(integration=integration).exists()


def assert_unchanged(integration: Integration, *, with_set: bool = True) -> None:
    row = stored(integration)
    fields = ("status", "deactivated_at", "disconnected_at", "connection_status", "updated_at")
    assert [getattr(row, field) for field in fields] == [
        getattr(integration, field) for field in fields
    ]
    assert row.account_id == integration.account_id
    assert has_set(integration) is with_set


def actions(sink: RecordingSink) -> list[str]:
    return [event.action for event in sink.events]


# --- RF-INT-06: the happy paths ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_RF_INT_06_deactivate_answers_the_inactive_integration(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a)
    user = member(org_a, role)

    response = post(client, user, org_a.id, integration.pk, DEACTIVATE)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["status"]) == (str(integration.pk), "inactive")
    assert body["management"]["deactivated_at"] is not None
    assert body["management"]["credentials"] is not None  # deactivating keeps the set
    assert "integration.reactivate" in body["allowed_actions"]
    assert stored(integration).status == "inactive"
    assert has_set(integration)
    [event] = recorded.events
    assert event.action == _A.INTEGRATION_DEACTIVATED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert world.operations == []


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_RF_INT_06_reactivate_inactive_answers_the_active_integration(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, **INACTIVE)

    response = post(client, member(org_a, role), org_a.id, integration.pk, REACTIVATE)

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["management"]["deactivated_at"]) == ("active", None)
    assert "connection_test" not in body  # an inactive one keeps its set: no test
    assert stored(integration).status == "active"
    assert actions(recorded) == [_A.INTEGRATION_REACTIVATED]
    assert world.operations == []


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
@pytest.mark.parametrize("state", [{}, INACTIVE], ids=["active", "inactive"])
def test_AC_INT_33_disconnect_answers_without_credentials_and_keeps_account(
    client: Client,
    org_a: Organization,
    role: Role,
    state: dict[str, Any],
    recorded: RecordingSink,
) -> None:
    integration = new_integration(org_a, **state)

    response = post(client, member(org_a, role), org_a.id, integration.pk, DISCONNECT)

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["connection_status"]) == ("disconnected", "unverified")
    management = body["management"]
    assert (management["credentials"], management["account_id"]) == (None, "X")
    assert management["disconnected_at"] is not None
    assert management["disconnect_blocked_reason"] is None
    assert "integration.disconnect" not in body["allowed_actions"]
    assert not has_set(integration)
    assert actions(recorded) == [_A.INTEGRATION_DISCONNECTED]
    assert world.operations == []


# --- AC-INT-25: transitions the state does not admit ---


def test_AC_INT_25_reactivate_active_returns_invalid_transition(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a)

    response = post(client, member(org_a, Role.OWNER), org_a.id, integration.pk, REACTIVATE)

    assert (response.status_code, response.json()["code"]) == (409, "invalid_transition")
    assert_unchanged(integration)
    [event] = recorded.events
    assert event.action == _A.TRANSITION_REJECTED
    assert event.metadata == {
        "entity": "integration",
        "entity_id": str(integration.pk),
        "integration_id": str(integration.pk),
        "status": "active",
        "event": "reactivate",
    }


@pytest.mark.parametrize(
    ("action", "state", "with_set"),
    [(DEACTIVATE, INACTIVE, True), (DISCONNECT, DISCONNECTED, False)],
    ids=["deactivate-inactive", "disconnect-disconnected"],
)
def test_AC_INT_25_other_rejected_transitions_are_audited(
    client: Client,
    org_a: Organization,
    action: str,
    state: dict[str, Any],
    with_set: bool,
    recorded: RecordingSink,
) -> None:
    integration = new_integration(org_a, **state)

    response = post(client, member(org_a, Role.ADMIN), org_a.id, integration.pk, action)

    assert (response.status_code, response.json()["code"]) == (409, "invalid_transition")
    assert_unchanged(integration, with_set=with_set)
    assert actions(recorded) == [_A.TRANSITION_REJECTED]


def test_AC_INT_33_reactivate_disconnected_without_set_requires_credentials(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, **DISCONNECTED)

    response = post(client, member(org_a, Role.OWNER), org_a.id, integration.pk, REACTIVATE)

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "validation_error"
    assert [(error["field"], error["code"]) for error in body["errors"]] == [
        ("credentials", "required")
    ]
    assert_unchanged(integration, with_set=False)
    assert recorded.events == []
    assert world.operations == []


def test_AC_INT_28_reactivate_onto_a_taken_name_is_400_taken(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, "Cuenta 1", **INACTIVE)
    new_integration(org_a, "cuenta 1", account="Y")

    response = post(client, member(org_a, Role.OWNER), org_a.id, integration.pk, REACTIVATE)

    assert response.status_code == 400
    assert [(e["field"], e["code"]) for e in response.json()["errors"]] == [("name", "taken")]
    assert_unchanged(integration)
    assert recorded.events == []


# --- AC-INT-33: pending charges and no physical deletion ---


def test_AC_INT_33_disconnect_with_pending_returns_409(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a)

    with override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=PENDING_PORT):
        response = post(client, member(org_a, Role.ADMIN), org_a.id, integration.pk, DISCONNECT)

    assert response.status_code == 409
    body = response.json()
    assert (body["code"], body["title"]) == ("pending_charges", "Cobros pendientes")
    assert_unchanged(integration)
    assert recorded.events == []


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
@pytest.mark.parametrize("state", [{}, INACTIVE, DISCONNECTED], ids=["a", "i", "d"])
def test_AC_INT_33_delete_is_405(
    client: Client, org_a: Organization, role: Role, state: dict[str, Any]
) -> None:
    integration = new_integration(org_a, **state)

    response = client.delete(
        f"/api/integrations/{integration.pk}/", headers=as_member(member(org_a, role), org_a.id)
    )

    assert response.status_code == 405
    assert_unchanged(integration, with_set=state != DISCONNECTED)


@pytest.mark.parametrize("state", [{}, INACTIVE], ids=["active", "inactive"])
def test_AC_INT_33_disconnect_blocked_reason_while_charges_are_pending(
    client: Client, org_a: Organization, state: dict[str, Any]
) -> None:
    integration = new_integration(org_a, **state)
    headers = as_member(member(org_a, Role.OWNER), org_a.id)

    with override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=PENDING_PORT):
        detail = client.get(f"/api/integrations/{integration.pk}/", headers=headers)
        listing = client.get("/api/integrations/", headers=headers)
    free = client.get(f"/api/integrations/{integration.pk}/", headers=headers)

    assert detail.json()["management"]["disconnect_blocked_reason"] == "pending_charges"
    [row] = listing.json()["results"]
    assert row["management"]["disconnect_blocked_reason"] == "pending_charges"
    assert free.json()["management"]["disconnect_blocked_reason"] is None


def test_AC_INT_33_disconnected_is_never_blocked(client: Client, org_a: Organization) -> None:
    integration = new_integration(org_a, **DISCONNECTED)
    headers = as_member(member(org_a, Role.ADMIN), org_a.id)

    with override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=PENDING_PORT):
        response = client.get(f"/api/integrations/{integration.pk}/", headers=headers)

    assert response.json()["management"]["disconnect_blocked_reason"] is None


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_30_no_blocked_reason_without_management(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration = new_integration(org_a)

    with override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=PENDING_PORT):
        response = client.get(
            f"/api/integrations/{integration.pk}/", headers=as_member(member(org_a, role), org_a.id)
        )

    assert response.status_code == 200
    assert "management" not in response.json()
    assert "pending_charges" not in response.content.decode()


# --- AC-INT-10, AC-INT-11, AC-INT-17: who and when ---


@pytest.mark.parametrize(("action", "state"), ADMITTED, ids=ADMITTED_IDS)
def test_AC_INT_10_lifecycle_other_org_404(
    client: Client, org_a: Organization, action: str, state: dict[str, Any], recorded: RecordingSink
) -> None:
    theirs = new_integration(new_org("B"), **state)
    owner = member(org_a, Role.OWNER)

    foreign = post(client, owner, org_a.id, theirs.pk, action)
    unknown = post(client, owner, org_a.id, uuid.uuid4(), action)

    assert (foreign.status_code, foreign.json()["code"]) == (404, "not_found")
    assert constant_part(foreign) == constant_part(unknown)
    assert_unchanged(theirs)
    assert recorded.events == []


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
@pytest.mark.parametrize(("action", "state"), ADMITTED, ids=ADMITTED_IDS)
def test_AC_INT_11_operator_cannot_change_lifecycle(
    client: Client,
    org_a: Organization,
    role: Role,
    action: str,
    state: dict[str, Any],
    recorded: RecordingSink,
) -> None:
    integration = new_integration(org_a, **state)

    response = post(client, member(org_a, role), org_a.id, integration.pk, action)

    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert_unchanged(integration)
    assert recorded.events == []


@pytest.mark.parametrize(("action", "state"), ADMITTED, ids=ADMITTED_IDS)
def test_AC_INT_17_suspended_rejects_lifecycle(
    client: Client, org_a: Organization, action: str, state: dict[str, Any], recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, **state)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = post(client, owner, org_a.id, integration.pk, action)

    assert (response.status_code, response.json()["code"]) == (409, "organization_suspended")
    assert_unchanged(integration)
    assert recorded.events == []
