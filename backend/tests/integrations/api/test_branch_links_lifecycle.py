"""``POST /api/branch-links/{id}/deactivate/`` and ``/reactivate/`` (RN-INT-14, 18, 23; T-INT-17).

AC-INT-34 (deactivate): an ``owner`` or ``admin`` leaves the link inactive and the event
``branch_link.deactivated`` names it; its registers keep their own state (RN-INT-14). AC-INT-43:
reactivating gives back the same link, with the same Store reference and data, and
``branch_link.reactivated``; reactivating an active one is ``409 invalid_transition`` with
``transition.rejected`` (RN-INT-18, Q-429). AC-INT-46: reactivating does not require the integration
nor the ``Branch`` to be active (Q-431 b) restricts creation only). AC-INT-21: ``operator`` and
``viewer`` get ``403``. AC-INT-20: a link of B by id is the ``404`` of one that does not exist.
AC-INT-17: with the organization suspended both are ``409 organization_suspended``. In every refusal
the link stays and nothing but ``transition.rejected`` is audited. Values are synthetic.

Neither route calls the provider: the service imports no port of the engine (SPEC-03), and the
reference to the Store is only read.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client
from django.utils import timezone

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.models import BranchLink, CashRegister, Integration
from apps.integrations.services import branch_links
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.tenancy.models import Branch, Organization
from tests.integrations import test_integration_constraints as integrations
from tests.integrations.test_branch_link_constraints import INACTIVE, insert, new_branch
from tests.integrations.test_cash_register_constraints import insert as insert_register
from tests.tenancy.api.probe import (
    PLATFORM,
    add_member,
    as_member,
    constant_part,
    new_org,
    new_user,
)
from tests.tenancy.locking import set_status, system_ctx

pytestmark = pytest.mark.django_db

DEACTIVATE, REACTIVATE = "deactivate", "reactivate"
_A = IntegrationsAuditAction


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers (see T-INT-13)."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def member(organization: Organization, role: Role) -> User:
    user = new_user(f"{role.value}-{uuid.uuid4().hex[:8]}")
    add_member(organization, user, role)
    return user


def link_of(
    organization: Organization,
    *,
    active: bool = True,
    integration: Integration | None = None,
    branch: Branch | None = None,
) -> BranchLink:
    """A link with a Store reference and data; the integration and the ``Branch`` are new."""
    return insert(
        branch or new_branch(organization, f"{organization.name}-centro"),
        integration or integrations.insert(organization, f"{organization.name}-cuenta"),
        store_ref="store-1",
        store_origin="manual",
        data={"location": "Centro"},
        **({} if active else INACTIVE),
    )


def post(client: Client, user: User, organization_id: uuid.UUID, link_id: Any, action: str) -> Any:
    path = f"/api/branch-links/{link_id}/{action}/"
    return client.post(path, headers=as_member(user, organization_id))


def stored(link: BranchLink) -> BranchLink:
    return BranchLink.objects.unscoped(PLATFORM).get(pk=link.pk)


def register_state(register: CashRegister) -> tuple[bool, Any]:
    row = CashRegister.objects.unscoped(PLATFORM).get(pk=register.pk)
    return row.is_active, row.deactivated_at


def unchanged(link: BranchLink) -> bool:
    row = stored(link)
    return (row.is_active, row.deactivated_at, row.updated_at) == (
        link.is_active,
        link.deactivated_at,
        link.updated_at,
    )


# --- AC-INT-34: deactivate ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_34_deactivate_link_emits_event(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    link = link_of(org_a)
    register = insert_register(link)
    user = member(org_a, role)

    response = post(client, user, org_a.id, link.pk, DEACTIVATE)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["is_active"]) == (str(link.pk), False)
    assert body["deactivated_at"] is not None
    assert body["allowed_actions"] == ["branch_link.reactivate"]
    row = stored(link)
    assert (row.is_active, row.store_ref, row.data) == (False, "store-1", {"location": "Centro"})
    assert row.deactivated_at is not None
    assert register_state(register) == (True, None)  # RN-INT-14: the register keeps its state
    [event] = recorded.events
    assert event.action == _A.BRANCH_LINK_DEACTIVATED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert event.metadata == {"branch_link_id": str(link.pk)}


def test_RN_INT_18_deactivate_inactive_link_is_invalid_and_audited(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    link = link_of(org_a, active=False)

    response = post(client, member(org_a, Role.ADMIN), org_a.id, link.pk, DEACTIVATE)

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"
    assert unchanged(link)
    [event] = recorded.events
    assert event.action == _A.TRANSITION_REJECTED
    assert event.metadata == {
        "entity": "branch_link",
        "entity_id": str(link.pk),
        "branch_link_id": str(link.pk),
        "status": "inactive",
        "event": DEACTIVATE,
    }


# --- AC-INT-43: reactivate ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_43_reactivate_returns_same_link_and_store_ref(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    link = link_of(org_a, active=False)
    register = insert_register(link)
    user = member(org_a, role)

    response = post(client, user, org_a.id, link.pk, REACTIVATE)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["store_ref"], body["store_origin"]) == (
        str(link.pk),
        "store-1",
        "manual",
    )
    assert (body["is_active"], body["deactivated_at"]) == (True, None)
    assert body["data"] == {"location": "Centro"}
    assert body["allowed_actions"] == ["branch_link.deactivate"]
    row = stored(link)
    assert (row.is_active, row.deactivated_at, row.store_ref) == (True, None, "store-1")
    assert (row.branch_id, row.integration_id) == (link.branch_id, link.integration_id)
    assert BranchLink.objects.unscoped(PLATFORM).filter(branch_id=link.branch_id).count() == 1
    assert register_state(register) == (True, None)
    [event] = recorded.events
    assert event.action == _A.BRANCH_LINK_REACTIVATED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert event.metadata == {"branch_link_id": str(link.pk)}


def test_AC_INT_43_reactivate_active_is_invalid_and_audited(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    link = link_of(org_a)
    user = member(org_a, Role.OWNER)

    response = post(client, user, org_a.id, link.pk, REACTIVATE)

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"
    assert unchanged(link)
    [event] = recorded.events
    assert event.action == _A.TRANSITION_REJECTED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert event.metadata == {
        "entity": "branch_link",
        "entity_id": str(link.pk),
        "branch_link_id": str(link.pk),
        "status": "active",
        "event": REACTIVATE,
    }


# --- AC-INT-46: reactivate over an inactive integration or Branch ---


def _inactive_integration(organization: Organization) -> dict[str, Any]:
    return {"integration": integrations.insert(organization, "inactiva", **integrations.INACTIVE)}


def _disconnected_integration(organization: Organization) -> dict[str, Any]:
    state = integrations.DISCONNECTED
    return {"integration": integrations.insert(organization, "desconectada", **state)}


def _inactive_branch(organization: Organization) -> dict[str, Any]:
    branch = new_branch(organization, "cerrada")
    rows = Branch.objects.unscoped(PLATFORM).filter(pk=branch.pk)
    rows.update(is_active=False, deactivated_at=timezone.now())
    return {"branch": rows.get()}


@pytest.mark.parametrize(
    "inactive",
    [_inactive_integration, _disconnected_integration, _inactive_branch],
    ids=["integration-inactive", "integration-disconnected", "branch-inactive"],
)
def test_AC_INT_46_reactivate_link_with_inactive_integration_or_branch(
    client: Client, org_a: Organization, inactive: Any, recorded: RecordingSink
) -> None:
    link = link_of(org_a, active=False, **inactive(org_a))

    response = post(client, member(org_a, Role.ADMIN), org_a.id, link.pk, REACTIVATE)

    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert stored(link).is_active is True
    assert [event.action for event in recorded.events] == [_A.BRANCH_LINK_REACTIVATED]


# --- AC-INT-21: operator and viewer ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
@pytest.mark.parametrize(("action", "active"), [(DEACTIVATE, True), (REACTIVATE, False)])
def test_AC_INT_21_operator_cannot_deactivate_link(
    client: Client,
    org_a: Organization,
    role: Role,
    action: str,
    active: bool,
    recorded: RecordingSink,
) -> None:
    link = link_of(org_a, active=active)

    response = post(client, member(org_a, role), org_a.id, link.pk, action)

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert unchanged(link)
    assert recorded.events == []


# --- AC-INT-20: another organization ---


@pytest.mark.parametrize(("action", "active"), [(DEACTIVATE, True), (REACTIVATE, False)])
def test_AC_INT_20_deactivate_other_org_link_404(
    client: Client, org_a: Organization, action: str, active: bool, recorded: RecordingSink
) -> None:
    foreign = link_of(new_org("B"), active=active)
    owner = member(org_a, Role.OWNER)

    response = post(client, owner, org_a.id, foreign.pk, action)
    missing = post(client, owner, org_a.id, uuid.uuid4(), action)

    assert (response.status_code, missing.status_code) == (404, 404)
    assert response.json()["code"] == "not_found"
    assert constant_part(response) == constant_part(missing)
    assert unchanged(foreign)
    assert recorded.events == []


# --- AC-INT-17: suspended ---


@pytest.mark.parametrize(("action", "active"), [(DEACTIVATE, True), (REACTIVATE, False)])
def test_AC_INT_17_suspended_rejects_link_writes(
    client: Client, org_a: Organization, action: str, active: bool, recorded: RecordingSink
) -> None:
    link = link_of(org_a, active=active)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = post(client, owner, org_a.id, link.pk, action)

    assert response.status_code == 409
    assert response.json()["code"] == "organization_suspended"
    assert unchanged(link)
    assert recorded.events == []
    read = client.get(f"/api/branch-links/{link.pk}/", headers=as_member(owner, org_a.id))
    assert read.status_code == 200  # reading still works (RN-INT-15)


# --- RN-INT-17: one trigger per event, and the event is in the transaction ---


def test_RN_INT_17_link_services_are_the_triggers_of_their_events() -> None:
    assert AUDIT_TRIGGERS[_A.BRANCH_LINK_DEACTIVATED] is branch_links.deactivate_link
    assert AUDIT_TRIGGERS[_A.BRANCH_LINK_REACTIVATED] is branch_links.reactivate_link


def test_RN_INT_17_deactivation_and_its_event_are_one_transaction(
    org_a: Organization, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The event fails: the link stays active."""
    link = link_of(org_a)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("audit down")

    monkeypatch.setattr(branch_links, "record_event", broken)
    with pytest.raises(RuntimeError):
        branch_links.deactivate_link(system_ctx(org_a.id), link.pk)

    assert unchanged(link)
