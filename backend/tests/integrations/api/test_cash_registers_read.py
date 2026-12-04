"""``GET /api/cash-registers/`` and ``GET /api/cash-registers/{id}/`` (RF-INT-09; T-INT-18).

The listing of A returns A's registers, active and inactive, in the representation of design.md
§6.5, with the ``is_usable`` the backend computes (RN-INT-26), and filters by ``branch_id``,
``integration_id`` and ``is_active``. AC-INT-20: a register of B by id is the ``404`` of one that
does not exist, the listing of A never carries B's, and a filter that names B's ``Branch`` or
integration is that same ``404``. AC-INT-21: ``operator`` and ``viewer`` read the registers, with no
``allowed_actions``; ``owner`` and ``admin`` get the actions that the state of each one allows.
AC-INT-17: with the organization suspended an ``owner`` still reads them. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client
from django.utils import timezone

from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.models import BranchLink, CashRegister
from apps.tenancy.models import Organization
from tests.integrations.test_cash_register_constraints import INACTIVE, insert, linked
from tests.tenancy.api.probe import (
    PLATFORM,
    add_member,
    as_member,
    constant_part,
    new_org,
    new_user,
)
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

REGISTERS = "/api/cash-registers/"
FIELDS = {
    "id",
    "branch_id",
    "integration_id",
    "name",
    "provider_ref",
    "origin",
    "is_active",
    "is_usable",
    "deactivated_at",
    "created_at",
    "allowed_actions",
}
ON_ACTIVE = ["cash_register.update", "cash_register.deactivate"]
ON_INACTIVE = ["cash_register.update", "cash_register.reactivate"]


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers (see T-INT-13)."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


@pytest.fixture
def org_b() -> Organization:
    return new_org("B")


def member(organization: Organization, role: Role) -> User:
    user = new_user(f"{role.value}-{uuid.uuid4().hex[:8]}")
    add_member(organization, user, role)
    return user


def seed(organization: Organization) -> tuple[BranchLink, CashRegister, CashRegister]:
    """One link with an active register and an inactive one."""
    link = linked(organization, f"{organization.name}-centro", f"{organization.name}-cuenta")
    active = insert(link, "Caja 1", provider_ref="pos-1")
    inactive = insert(link, "Caja 2", **INACTIVE)
    return link, active, inactive


def get(client: Client, user: User, organization_id: uuid.UUID, path: str) -> Any:
    return client.get(path, headers=as_member(user, organization_id))


def rows(response: Any) -> dict[str, dict[str, Any]]:
    return {row["id"]: row for row in response.json()["results"]}


# --- RF-INT-09: the listing of A ---


def test_RF_INT_09_list_returns_org_registers(client: Client, org_a: Organization) -> None:
    link, active, inactive = seed(org_a)

    response = get(client, member(org_a, Role.ADMIN), org_a.id, REGISTERS)

    assert response.status_code == 200
    listed = rows(response)
    assert set(listed) == {str(active.pk), str(inactive.pk)}
    row = listed[str(active.pk)]
    assert set(row) == FIELDS
    assert (row["branch_id"], row["integration_id"]) == (
        str(link.branch_id),
        str(link.integration_id),
    )
    assert (row["name"], row["provider_ref"], row["origin"]) == ("Caja 1", "pos-1", "manual")
    assert (row["is_active"], row["is_usable"], row["deactivated_at"]) == (True, True, None)
    assert row["allowed_actions"] == ON_ACTIVE
    gone = listed[str(inactive.pk)]
    assert (gone["is_active"], gone["is_usable"]) == (False, False)
    assert gone["deactivated_at"] is not None
    assert gone["allowed_actions"] == ON_INACTIVE


@pytest.mark.parametrize(
    ("query", "expected"),
    [("is_active=true", "active"), ("is_active=false", "inactive"), ("integration", "both")],
)
def test_RF_INT_09_list_filters(
    client: Client, org_a: Organization, query: str, expected: str
) -> None:
    link, active, inactive = seed(org_a)
    other = insert(linked(org_a, "Norte", "Cuenta 3"))
    if query == "integration":
        query = f"integration_id={link.integration_id}"
    expected_ids = {
        "active": {str(active.pk)},
        "inactive": {str(inactive.pk)},
        "both": {str(active.pk), str(inactive.pk)},
    }[expected]
    viewer = member(org_a, Role.VIEWER)

    response = get(client, viewer, org_a.id, f"{REGISTERS}?{query}&branch_id={link.branch_id}")

    assert response.status_code == 200
    assert set(rows(response)) == expected_ids
    by_branch = get(client, viewer, org_a.id, f"{REGISTERS}?branch_id={link.branch_id}")
    assert str(other.pk) not in rows(by_branch)


@pytest.mark.parametrize("query", ["branch_id=x", "integration_id=1", "is_active=yes"])
def test_RF_INT_09_invalid_filter_is_400(client: Client, org_a: Organization, query: str) -> None:
    response = get(client, member(org_a, Role.OWNER), org_a.id, f"{REGISTERS}?{query}")

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert [error["field"] for error in response.json()["errors"]] == [query.split("=")[0]]


def test_RF_INT_09_retrieve_returns_the_register(client: Client, org_a: Organization) -> None:
    _, _, inactive = seed(org_a)

    response = get(client, member(org_a, Role.OWNER), org_a.id, f"{REGISTERS}{inactive.pk}/")

    assert response.status_code == 200
    assert set(response.json()) == FIELDS
    assert response.json()["id"] == str(inactive.pk)
    assert response.json()["allowed_actions"] == ON_INACTIVE


# --- RN-INT-26: is_usable is the backend's ---


def test_AC_INT_40_register_of_inactive_link_is_active_but_not_usable(
    client: Client, org_a: Organization
) -> None:
    link, active, _ = seed(org_a)
    BranchLink.objects.unscoped(PLATFORM).filter(pk=link.pk).update(
        is_active=False, deactivated_at=timezone.now()
    )

    response = get(client, member(org_a, Role.VIEWER), org_a.id, f"{REGISTERS}{active.pk}/")

    assert response.status_code == 200
    assert (response.json()["is_active"], response.json()["is_usable"]) == (True, False)


# --- AC-INT-20: B's registers ---


def test_AC_INT_20_cash_register_of_other_org_404(
    client: Client, org_a: Organization, org_b: Organization
) -> None:
    seed(org_a)
    link_b, register_b, _ = seed(org_b)
    owner = member(org_a, Role.OWNER)

    foreign = get(client, owner, org_a.id, f"{REGISTERS}{register_b.pk}/")
    unknown = get(client, owner, org_a.id, f"{REGISTERS}{uuid.uuid4()}/")

    assert (foreign.status_code, unknown.status_code) == (404, 404)
    assert constant_part(foreign) == constant_part(unknown)
    assert foreign.json()["code"] == "not_found"
    for name, value in (("branch_id", link_b.branch_id), ("integration_id", link_b.integration_id)):
        filtered = get(client, owner, org_a.id, f"{REGISTERS}?{name}={value}")
        missing = get(client, owner, org_a.id, f"{REGISTERS}?{name}={uuid.uuid4()}")
        assert (filtered.status_code, missing.status_code) == (404, 404)
        assert constant_part(filtered) == constant_part(missing)
        assert str(value) not in filtered.content.decode()


def test_AC_INT_20_list_excludes_other_org(
    client: Client, org_a: Organization, org_b: Organization
) -> None:
    _, active, inactive = seed(org_a)
    link_b, register_b, gone_b = seed(org_b)

    response = get(client, member(org_a, Role.OWNER), org_a.id, REGISTERS)

    assert response.status_code == 200
    assert set(rows(response)) == {str(active.pk), str(inactive.pk)}
    body = response.content.decode()
    for value in (register_b.pk, gone_b.pk, link_b.branch_id, link_b.integration_id, org_b.id):
        assert str(value) not in body


# --- AC-INT-21 and AC-INT-17: every role reads, also suspended ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_21_viewer_can_read_cash_registers(
    client: Client, org_a: Organization, role: Role
) -> None:
    _, active, inactive = seed(org_a)
    user = member(org_a, role)

    listed = get(client, user, org_a.id, REGISTERS)
    seen = get(client, user, org_a.id, f"{REGISTERS}{active.pk}/")

    assert (listed.status_code, seen.status_code) == (200, 200)
    assert set(rows(listed)) == {str(active.pk), str(inactive.pk)}
    assert [row["allowed_actions"] for row in listed.json()["results"]] == [[], []]
    assert (seen.json()["allowed_actions"], seen.json()["is_usable"]) == ([], True)


def test_AC_INT_17_suspended_owner_reads_cash_registers(
    client: Client, org_a: Organization
) -> None:
    """``cash_register.read`` is a ``READ``; the other actions are ``WRITE``: none is offered."""
    _, active, inactive = seed(org_a)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    listed = get(client, owner, org_a.id, REGISTERS)
    seen = get(client, owner, org_a.id, f"{REGISTERS}{active.pk}/")

    assert (listed.status_code, seen.status_code) == (200, 200)
    assert set(rows(listed)) == {str(active.pk), str(inactive.pk)}
    assert [row["allowed_actions"] for row in listed.json()["results"]] == [[], []]
    assert seen.json()["allowed_actions"] == []


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_RN_INT_25_no_write_route_yet(client: Client, org_a: Organization, method: str) -> None:
    """Creating arrives with its own task; a register is never deleted nor replaced whole.

    ``PATCH`` of one register is T-INT-19's (``test_cash_registers_lifecycle.py``).
    """
    _, active, _ = seed(org_a)
    headers = as_member(member(org_a, Role.OWNER), org_a.id)
    paths = [REGISTERS] if method == "patch" else [REGISTERS, f"{REGISTERS}{active.pk}/"]

    for path in paths:
        assert getattr(client, method)(path, headers=headers).status_code == 405
