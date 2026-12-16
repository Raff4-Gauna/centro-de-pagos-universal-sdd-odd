"""``GET /api/branch-links/`` and ``GET /api/branch-links/{id}/`` (RF-INT-10, RN-INT-25; T-INT-16).

AC-INT-34 (listing): the listing of A returns A's links, active and inactive, in the representation
of design.md §6.5, and filters by ``branch_id``, ``integration_id`` and ``is_active``. AC-INT-20:
a link of B by id is the ``404`` of one that does not exist, the listing of A never carries B's, and
a filter that names B's ``Branch`` or integration is that same ``404``. AC-INT-21: ``operator`` and
``viewer`` read the links, with no ``allowed_actions``; ``owner`` and ``admin`` get the lifecycle
action that the state of each link allows. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client

from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.models import BranchLink
from apps.tenancy.models import Branch, Organization
from tests.integrations.test_branch_link_constraints import (
    INACTIVE,
    insert,
    new_branch,
    new_integration,
)
from tests.tenancy.api.probe import add_member, as_member, constant_part, new_org, new_user
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

LINKS = "/api/branch-links/"
FIELDS = {
    "id",
    "branch_id",
    "integration_id",
    "store_ref",
    "store_origin",
    "data",
    "is_active",
    "deactivated_at",
    "created_at",
    "allowed_actions",
}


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


def seed(organization: Organization) -> tuple[Branch, BranchLink, BranchLink]:
    """A ``Branch`` linked to two integrations: one link active with a Store, one inactive."""
    branch = new_branch(organization, f"{organization.name}-centro")
    first = new_integration(organization, f"{organization.name}-cuenta-1")
    second = new_integration(organization, f"{organization.name}-cuenta-2")
    active = insert(
        branch, first, store_ref="store-1", store_origin="manual", data={"location": "Centro"}
    )
    inactive = insert(branch, second, **INACTIVE)
    return branch, active, inactive


def get(client: Client, user: User, organization_id: uuid.UUID, path: str) -> Any:
    return client.get(path, headers=as_member(user, organization_id))


def ids(response: Any) -> set[str]:
    return {row["id"] for row in response.json()["results"]}


# --- AC-INT-34: the listing of A ---


def test_AC_INT_34_list_returns_org_links(client: Client, org_a: Organization) -> None:
    branch, active, inactive = seed(org_a)
    admin = member(org_a, Role.ADMIN)

    response = get(client, admin, org_a.id, LINKS)

    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()["results"]}
    assert set(rows) == {str(active.pk), str(inactive.pk)}
    row = rows[str(active.pk)]
    assert set(row) == FIELDS
    assert row["branch_id"] == str(branch.pk)
    assert row["integration_id"] == str(active.integration_id)
    assert (row["store_ref"], row["store_origin"]) == ("store-1", "manual")
    assert row["data"] == {"location": "Centro"}
    assert (row["is_active"], row["deactivated_at"]) == (True, None)
    assert row["allowed_actions"] == ["branch_link.deactivate"]
    gone = rows[str(inactive.pk)]
    assert (gone["is_active"], gone["store_ref"], gone["store_origin"]) == (False, "", "none")
    assert gone["deactivated_at"] is not None
    assert gone["allowed_actions"] == ["branch_link.reactivate"]


@pytest.mark.parametrize(
    ("query", "expected"),
    [("is_active=true", "active"), ("is_active=false", "inactive"), ("integration", "active")],
)
def test_AC_INT_34_list_filters(
    client: Client, org_a: Organization, query: str, expected: str
) -> None:
    branch, active, inactive = seed(org_a)
    other = insert(new_branch(org_a, "Norte"), new_integration(org_a, "Cuenta 3"))
    if query == "integration":
        query = f"integration_id={active.integration_id}"
    viewer = member(org_a, Role.VIEWER)

    response = get(client, viewer, org_a.id, f"{LINKS}?{query}&branch_id={branch.pk}")

    assert response.status_code == 200
    assert ids(response) == {str({"active": active, "inactive": inactive}[expected].pk)}
    assert str(other.pk) not in ids(get(client, viewer, org_a.id, f"{LINKS}?branch_id={branch.pk}"))


@pytest.mark.parametrize("query", ["branch_id=x", "integration_id=1", "is_active=yes"])
def test_AC_INT_34_invalid_filter_is_400(client: Client, org_a: Organization, query: str) -> None:
    response = get(client, member(org_a, Role.OWNER), org_a.id, f"{LINKS}?{query}")

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert [error["field"] for error in response.json()["errors"]] == [query.split("=")[0]]


def test_AC_INT_34_retrieve_returns_the_link(client: Client, org_a: Organization) -> None:
    _, _, inactive = seed(org_a)
    owner = member(org_a, Role.OWNER)

    response = get(client, owner, org_a.id, f"{LINKS}{inactive.pk}/")

    assert response.status_code == 200
    assert set(response.json()) == FIELDS
    assert response.json()["id"] == str(inactive.pk)
    assert response.json()["allowed_actions"] == ["branch_link.reactivate"]


# --- AC-INT-20: B's links ---


def test_AC_INT_20_link_of_other_org_404(
    client: Client, org_a: Organization, org_b: Organization
) -> None:
    seed(org_a)
    branch_b, link_b, _ = seed(org_b)
    owner = member(org_a, Role.OWNER)

    foreign = get(client, owner, org_a.id, f"{LINKS}{link_b.pk}/")
    unknown = get(client, owner, org_a.id, f"{LINKS}{uuid.uuid4()}/")

    assert (foreign.status_code, unknown.status_code) == (404, 404)
    assert constant_part(foreign) == constant_part(unknown)
    assert foreign.json()["code"] == "not_found"
    for name, value in (("branch_id", branch_b.pk), ("integration_id", link_b.integration_id)):
        filtered = get(client, owner, org_a.id, f"{LINKS}?{name}={value}")
        missing = get(client, owner, org_a.id, f"{LINKS}?{name}={uuid.uuid4()}")
        assert (filtered.status_code, missing.status_code) == (404, 404)
        assert constant_part(filtered) == constant_part(missing)
        assert str(value) not in filtered.content.decode()


def test_AC_INT_20_list_excludes_other_org(
    client: Client, org_a: Organization, org_b: Organization
) -> None:
    _, active, inactive = seed(org_a)
    branch_b, link_b, gone_b = seed(org_b)

    response = get(client, member(org_a, Role.OWNER), org_a.id, LINKS)

    assert response.status_code == 200
    assert ids(response) == {str(active.pk), str(inactive.pk)}
    body = response.content.decode()
    for value in (link_b.pk, gone_b.pk, branch_b.pk, link_b.integration_id, org_b.id):
        assert str(value) not in body


# --- AC-INT-21: every role reads ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_21_operator_and_viewer_can_read_links(
    client: Client, org_a: Organization, role: Role
) -> None:
    _, active, inactive = seed(org_a)
    user = member(org_a, role)

    listed = get(client, user, org_a.id, LINKS)
    seen = get(client, user, org_a.id, f"{LINKS}{active.pk}/")

    assert (listed.status_code, seen.status_code) == (200, 200)
    assert ids(listed) == {str(active.pk), str(inactive.pk)}
    assert [row["allowed_actions"] for row in listed.json()["results"]] == [[], []]
    assert seen.json()["allowed_actions"] == []


def test_AC_INT_21_suspended_organization_still_reads_without_actions(
    client: Client, org_a: Organization
) -> None:
    """``branch_link.read`` is a ``READ``; the lifecycle actions are ``WRITE``: none is offered."""
    _, active, _ = seed(org_a)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    listed = get(client, owner, org_a.id, LINKS)
    seen = get(client, owner, org_a.id, f"{LINKS}{active.pk}/")

    assert (listed.status_code, seen.status_code) == (200, 200)
    assert [row["allowed_actions"] for row in listed.json()["results"]] == [[], []]
    assert seen.json()["allowed_actions"] == []


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_RN_INT_25_link_is_neither_edited_nor_deleted(
    client: Client, org_a: Organization, method: str
) -> None:
    """It is created (T-INT-38) and deactivated or reactivated (T-INT-17), nothing else."""
    _, active, _ = seed(org_a)
    headers = as_member(member(org_a, Role.OWNER), org_a.id)

    for path in (LINKS, f"{LINKS}{active.pk}/"):
        assert getattr(client, method)(path, headers=headers).status_code == 405
    assert client.post(f"{LINKS}{active.pk}/", headers=headers).status_code == 405
