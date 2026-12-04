"""``PATCH /api/cash-registers/{id}/``, ``…/deactivate/`` and ``…/reactivate/`` (T-INT-19).

RF-INT-09: owner and admin rename (the provider reference stays, design.md §4.6), deactivate and
reactivate, each with its event. Q-413 a): editing onto a name taken among the active registers of
the link is ``409 conflict``; reactivating onto one is ``400`` ``name``: ``taken``. RN-INT-18:
invalid transitions are ``409`` with ``transition.rejected``. AC-INT-46: reactivating over an
inactive ``Branch``, link or integration is accepted and stays not usable. AC-INT-21 (``403``),
AC-INT-20 (``404``) and AC-INT-17 (``organization_suspended``) leave the register as it was and
audit nothing. No route calls the provider. Values are synthetic.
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
from apps.integrations.services import cash_registers
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.tenancy.models import Branch, Organization
from tests.integrations.test_cash_register_constraints import INACTIVE, insert, linked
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

REGISTERS = "/api/cash-registers/"
PATCH, DEACTIVATE, REACTIVATE = "patch", "deactivate", "reactivate"
# Each write and the state of the register it acts on.
WRITES = [(PATCH, True), (DEACTIVATE, True), (REACTIVATE, False)]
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


def register_of(organization: Organization, *, active: bool = True) -> Any:
    link = linked(organization, f"{organization.name}-centro", f"{organization.name}-cuenta")
    return insert(link, "Caja 1", provider_ref="pos-1", **({} if active else INACTIVE))


def write(
    client: Client,
    user: User,
    organization_id: uuid.UUID,
    register_id: Any,
    action: str,
    body: dict[str, Any] | None = None,
) -> Any:
    headers, path = as_member(user, organization_id), f"{REGISTERS}{register_id}/"
    if action == PATCH:
        return client.patch(path, body or {"name": "Otra"}, "application/json", headers=headers)
    return client.post(f"{path}{action}/", headers=headers)


def stored(register: CashRegister) -> CashRegister:
    return CashRegister.objects.unscoped(PLATFORM).get(pk=register.pk)


def unchanged(register: CashRegister) -> bool:
    row = stored(register)
    fields = ("name", "provider_ref", "is_active", "deactivated_at", "updated_at")
    return all(getattr(row, field) == getattr(register, field) for field in fields)


def field_codes(response: Any) -> dict[str, str]:
    return {error["field"]: error["code"] for error in response.json()["errors"]}


# --- RF-INT-09: edit ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
@pytest.mark.parametrize("active", [True, False], ids=["active", "inactive"])
def test_RF_INT_09_patch_renames_and_keeps_provider_ref(
    client: Client, org_a: Organization, role: Role, active: bool, recorded: RecordingSink
) -> None:
    register = register_of(org_a, active=active)
    user = member(org_a, role)

    response = write(client, user, org_a.id, register.pk, PATCH, {"name": "  Caja Norte "})

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["name"], body["provider_ref"], body["is_active"]) == (
        str(register.pk),
        "Caja Norte",
        "pos-1",
        active,
    )
    row = stored(register)
    assert (row.name, row.provider_ref, row.is_active) == ("Caja Norte", "pos-1", active)
    [event] = recorded.events
    assert event.action == _A.CASH_REGISTER_UPDATED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert event.metadata == {"cash_register_id": str(register.pk), "changed_fields": ["name"]}


def test_RF_INT_09_patch_with_the_same_name_writes_nothing(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    register, admin = register_of(org_a), member(org_a, Role.ADMIN)

    response = write(client, admin, org_a.id, register.pk, PATCH, {"name": " Caja 1"})

    assert response.status_code == 200
    assert unchanged(register)
    assert recorded.events == []


@pytest.mark.parametrize(
    ("body", "codes"),
    [
        ({"name": "Caja 2", "provider_ref": "pos-9"}, {"provider_ref": "unknown_field"}),
        ({"is_active": False}, {"is_active": "unknown_field"}),
        ({"name": "   "}, {"name": "blank"}),
        ({"name": 7}, {"name": "invalid"}),
        ({"name": "x" * 121}, {"name": "max_length"}),
    ],
    ids=["provider-ref", "is-active", "blank", "not-text", "too-long"],
)
def test_RF_INT_09_patch_rejects_a_wrong_body(
    client: Client,
    org_a: Organization,
    body: dict[str, Any],
    codes: dict[str, str],
    recorded: RecordingSink,
) -> None:
    register = register_of(org_a)

    response = write(client, member(org_a, Role.OWNER), org_a.id, register.pk, PATCH, body)

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert field_codes(response) == codes
    assert unchanged(register)
    assert recorded.events == []


@pytest.mark.parametrize("name", ["Caja 2", "  CAJA 2 "])
def test_Q_413_patch_onto_taken_name_is_conflict(
    client: Client, org_a: Organization, name: str, recorded: RecordingSink
) -> None:
    register, admin = register_of(org_a), member(org_a, Role.ADMIN)
    insert(BranchLink.objects.unscoped(PLATFORM).get(branch_id=register.branch_id), "Caja 2")

    response = write(client, admin, org_a.id, register.pk, PATCH, {"name": name})

    assert response.status_code == 409
    assert response.json()["code"] == "conflict"
    assert unchanged(register)
    assert recorded.events == []


# --- RF-INT-09, RN-INT-18: deactivate and reactivate ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_RF_INT_09_deactivate_then_reactivate_the_same_register(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    register = register_of(org_a)
    user = member(org_a, role)

    gone = write(client, user, org_a.id, register.pk, DEACTIVATE)
    back = write(client, user, org_a.id, register.pk, REACTIVATE)

    states = [(r.status_code, r.json()["is_active"], r.json()["is_usable"]) for r in (gone, back)]
    assert states == [(200, False, False), (200, True, True)]
    assert (gone.json()["deactivated_at"] is not None, back.json()["deactivated_at"]) == (
        True,
        None,
    )
    assert gone.json()["allowed_actions"] == ["cash_register.update", "cash_register.reactivate"]
    row = stored(register)
    assert (row.is_active, row.deactivated_at, row.name, row.provider_ref) == (
        True,
        None,
        "Caja 1",
        "pos-1",
    )
    assert [(e.action, e.metadata) for e in recorded.events] == [
        (_A.CASH_REGISTER_DEACTIVATED, {"cash_register_id": str(register.pk)}),
        (_A.CASH_REGISTER_REACTIVATED, {"cash_register_id": str(register.pk)}),
    ]


@pytest.mark.parametrize(("action", "active"), [(DEACTIVATE, False), (REACTIVATE, True)])
def test_RN_INT_18_cash_register_invalid_transitions_audited(
    client: Client, org_a: Organization, action: str, active: bool, recorded: RecordingSink
) -> None:
    register = register_of(org_a, active=active)
    user = member(org_a, Role.ADMIN)

    response = write(client, user, org_a.id, register.pk, action)

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"
    assert unchanged(register)
    [event] = recorded.events
    assert event.action == _A.TRANSITION_REJECTED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert event.metadata == {
        "entity": "cash_register",
        "entity_id": str(register.pk),
        "cash_register_id": str(register.pk),
        "status": "active" if active else "inactive",
        "event": action,
    }


def test_Q_413_reactivate_with_taken_name(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    register = register_of(org_a, active=False)
    insert(BranchLink.objects.unscoped(PLATFORM).get(branch_id=register.branch_id), "CAJA 1")

    response = write(client, member(org_a, Role.OWNER), org_a.id, register.pk, REACTIVATE)

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert field_codes(response) == {"name": "taken"}
    assert unchanged(register)
    assert recorded.events == []


# --- AC-INT-46: reactivate over an inactive Branch, link or integration ---


def switch(register: CashRegister, part: str, active: bool) -> None:
    """The register's ``Branch``, link or integration, active or inactive, without a service."""
    when = None if active else timezone.now()
    if part == "integration":
        accounts = Integration.objects.unscoped(PLATFORM).filter(pk=register.integration_id)
        accounts.update(status="active" if active else "inactive", deactivated_at=when)
        return
    model, key = (Branch, "pk") if part == "branch" else (BranchLink, "branch_id")
    rows = model.objects.unscoped(PLATFORM).filter(**{key: register.branch_id})
    rows.update(is_active=active, deactivated_at=when)


@pytest.mark.parametrize("part", ["branch", "link", "integration"])
def test_AC_INT_46_reactivate_cash_register_with_inactive_branch_stays_not_usable(
    client: Client, org_a: Organization, part: str, recorded: RecordingSink
) -> None:
    register = register_of(org_a, active=False)
    switch(register, part, False)
    user = member(org_a, Role.ADMIN)

    response = write(client, user, org_a.id, register.pk, REACTIVATE)

    assert response.status_code == 200
    assert (response.json()["is_active"], response.json()["is_usable"]) == (True, False)
    assert stored(register).is_active is True
    assert [event.action for event in recorded.events] == [_A.CASH_REGISTER_REACTIVATED]
    switch(register, part, True)  # usable again once what was inactive is active (RN-INT-26)
    seen = client.get(f"{REGISTERS}{register.pk}/", headers=as_member(user, org_a.id))
    assert seen.json()["is_usable"] is True


# --- AC-INT-21: operator and viewer ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
@pytest.mark.parametrize(("action", "active"), WRITES)
def test_AC_INT_21_operator_cannot_edit_or_deactivate_cash_register(
    client: Client,
    org_a: Organization,
    role: Role,
    action: str,
    active: bool,
    recorded: RecordingSink,
) -> None:
    register = register_of(org_a, active=active)

    response = write(client, member(org_a, role), org_a.id, register.pk, action)

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert unchanged(register)
    assert recorded.events == []


# --- AC-INT-20: another organization ---


@pytest.mark.parametrize(("action", "active"), WRITES)
def test_AC_INT_20_patch_other_org_cash_register_404(
    client: Client, org_a: Organization, action: str, active: bool, recorded: RecordingSink
) -> None:
    foreign = register_of(new_org("B"), active=active)
    owner = member(org_a, Role.OWNER)

    response = write(client, owner, org_a.id, foreign.pk, action)
    missing = write(client, owner, org_a.id, uuid.uuid4(), action)

    assert (response.status_code, missing.status_code) == (404, 404)
    assert response.json()["code"] == "not_found"
    assert constant_part(response) == constant_part(missing)
    assert unchanged(foreign)
    assert recorded.events == []


# --- AC-INT-17: suspended ---


@pytest.mark.parametrize(("action", "active"), WRITES)
def test_AC_INT_17_suspended_rejects_cash_register_writes(
    client: Client, org_a: Organization, action: str, active: bool, recorded: RecordingSink
) -> None:
    register = register_of(org_a, active=active)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = write(client, owner, org_a.id, register.pk, action)

    assert response.status_code == 409
    assert response.json()["code"] == "organization_suspended"
    assert unchanged(register)
    assert recorded.events == []
    read = client.get(f"{REGISTERS}{register.pk}/", headers=as_member(owner, org_a.id))
    assert read.status_code == 200  # reading still works (RN-INT-15)


# --- RN-INT-17: one trigger per event, and the event is in the transaction ---


def test_RN_INT_17_register_services_are_the_triggers_of_their_events() -> None:
    assert AUDIT_TRIGGERS[_A.CASH_REGISTER_UPDATED] is cash_registers.update_cash_register
    assert AUDIT_TRIGGERS[_A.CASH_REGISTER_DEACTIVATED] is cash_registers.deactivate
    assert AUDIT_TRIGGERS[_A.CASH_REGISTER_REACTIVATED] is cash_registers.reactivate


@pytest.mark.parametrize(("action", "active"), WRITES)
def test_RN_INT_17_each_write_and_its_event_are_one_transaction(
    org_a: Organization, action: str, active: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The event fails: the register stays as it was."""
    register = register_of(org_a, active=active)

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("audit down")

    monkeypatch.setattr(cash_registers, "record_event", broken)
    ctx = system_ctx(org_a.id)
    services = {
        PATCH: lambda: cash_registers.update_cash_register(ctx, register.pk, {"name": "Otra"}),
        DEACTIVATE: lambda: cash_registers.deactivate(ctx, register.pk),
        REACTIVATE: lambda: cash_registers.reactivate(ctx, register.pk),
    }
    with pytest.raises(RuntimeError):
        services[action]()

    assert unchanged(register)
