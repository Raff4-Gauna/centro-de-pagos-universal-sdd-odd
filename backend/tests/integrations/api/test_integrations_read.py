"""``GET /api/integrations/`` and ``GET /api/integrations/{id}/`` (RF-INT-03, RN-INT-09; T-INT-22).

The listing returns the integrations of the active organization in every state, or only those of
``?status=active|inactive|disconnected``, paginated as the other lists. AC-INT-10: an integration
of another organization is the ``404`` of one that does not exist, and the listing never carries
it. AC-INT-12: a superuser/staff without membership gets the ``404`` of an unknown organization.
AC-INT-17: a suspended organization still lists and shows its integrations (``READ``), with no
write action offered. What each role sees of one integration is ``test_representation_by_role.py``.
Values are synthetic.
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
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.models import Integration
from apps.tenancy.models import Organization
from tests.integrations.test_integration_constraints import insert
from tests.tenancy.api.probe import add_member, as_member, constant_part, new_org, new_user
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

INTEGRATIONS = "/api/integrations/"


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


def seed(organization: Organization) -> dict[str, Integration]:
    """One integration in each activity state."""
    now = timezone.now()
    return {
        "active": insert(organization, f"{organization.name}-activa"),
        "inactive": insert(
            organization,
            f"{organization.name}-inactiva",
            status=IntegrationStatus.INACTIVE.value,
            deactivated_at=now,
        ),
        "disconnected": insert(
            organization,
            f"{organization.name}-desconectada",
            status=IntegrationStatus.DISCONNECTED.value,
            deactivated_at=now,
            disconnected_at=now,
        ),
    }


def get(client: Client, user: User, organization_id: uuid.UUID, path: str) -> Any:
    return client.get(path, headers=as_member(user, organization_id))


def ids(response: Any) -> set[str]:
    return {row["id"] for row in response.json()["results"]}


def everything_of(integrations: dict[str, Integration]) -> list[str]:
    """What would show that one of these leaked: its id, its name and its webhook key."""
    return [
        str(value)
        for integration in integrations.values()
        for value in (integration.pk, integration.name, integration.webhook_route_key)
    ]


# --- RF-INT-03: the listing and the detail ---


def test_RF_INT_03_list_returns_every_state_paginated(client: Client, org_a: Organization) -> None:
    mine = seed(org_a)

    response = get(client, member(org_a, Role.VIEWER), org_a.id, INTEGRATIONS)

    assert response.status_code == 200
    assert set(response.json()) == {"count", "next", "previous", "results"}
    assert response.json()["count"] == 3
    assert ids(response) == {str(integration.pk) for integration in mine.values()}


@pytest.mark.parametrize("status", [status.value for status in IntegrationStatus])
def test_RF_INT_03_list_filters_by_status(client: Client, org_a: Organization, status: str) -> None:
    mine = seed(org_a)

    response = get(client, member(org_a, Role.OWNER), org_a.id, f"{INTEGRATIONS}?status={status}")

    assert response.status_code == 200
    assert ids(response) == {str(mine[status].pk)}
    assert [row["status"] for row in response.json()["results"]] == [status]


@pytest.mark.parametrize("query", ["status=archived", "status=ACTIVE", "status=any"])
def test_RF_INT_03_invalid_status_is_400(client: Client, org_a: Organization, query: str) -> None:
    seed(org_a)

    response = get(client, member(org_a, Role.OWNER), org_a.id, f"{INTEGRATIONS}?{query}")

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert [error["field"] for error in response.json()["errors"]] == ["status"]


def test_RF_INT_03_detail_of_each_state(client: Client, org_a: Organization) -> None:
    mine = seed(org_a)
    viewer = member(org_a, Role.VIEWER)

    for status, integration in mine.items():
        response = get(client, viewer, org_a.id, f"{INTEGRATIONS}{integration.pk}/")

        assert response.status_code == 200
        assert (response.json()["id"], response.json()["status"]) == (str(integration.pk), status)


# --- AC-INT-10: another organization's integrations ---


def test_AC_INT_10_get_other_org_404_and_list_excludes(
    client: Client, org_a: Organization, org_b: Organization
) -> None:
    mine, theirs = seed(org_a), seed(org_b)
    owner = member(org_a, Role.OWNER)

    for integration in theirs.values():
        foreign = get(client, owner, org_a.id, f"{INTEGRATIONS}{integration.pk}/")
        unknown = get(client, owner, org_a.id, f"{INTEGRATIONS}{uuid.uuid4()}/")
        assert (foreign.status_code, unknown.status_code) == (404, 404)
        assert foreign.json()["code"] == "not_found"
        assert constant_part(foreign) == constant_part(unknown)
        assert not [value for value in everything_of(theirs) if value in foreign.content.decode()]

    listed = get(client, owner, org_a.id, INTEGRATIONS)

    assert ids(listed) == {str(integration.pk) for integration in mine.values()}
    body = listed.content.decode()
    assert not [value for value in [*everything_of(theirs), str(org_b.id)] if value in body]


# --- AC-INT-12: superuser or staff without membership ---


def test_AC_INT_12_superuser_without_membership_404(
    client: Client, org_a: Organization, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``User`` has no such flags (Q-228): set them as if it did; the resolution must not look."""
    integration = seed(org_a)["active"]
    outsider = member(new_org("C"), Role.OWNER)  # a member elsewhere, not of A
    unknown = get(client, member(org_a, Role.OWNER), uuid.uuid4(), INTEGRATIONS)
    monkeypatch.setattr(User, "is_superuser", True, raising=False)
    monkeypatch.setattr(User, "is_staff", True, raising=False)

    for path in (INTEGRATIONS, f"{INTEGRATIONS}{integration.pk}/"):
        response = get(client, outsider, org_a.id, path)

        assert (response.status_code, response.json()["code"]) == (404, "organization_not_found")
        assert constant_part(response) == constant_part(unknown)
        assert integration.name not in response.content.decode()


# --- AC-INT-17: suspended organization ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_17_suspended_owner_reads_integrations(
    client: Client, org_a: Organization, role: Role
) -> None:
    """``integration.read`` and ``read_detail`` are ``READ``; every other action is ``WRITE``."""
    mine = seed(org_a)
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    listed = get(client, user, org_a.id, INTEGRATIONS)
    seen = get(client, user, org_a.id, f"{INTEGRATIONS}{mine['active'].pk}/")

    assert (listed.status_code, seen.status_code) == (200, 200)
    assert ids(listed) == {str(integration.pk) for integration in mine.values()}
    assert [row["allowed_actions"] for row in listed.json()["results"]] == [[], [], []]
    assert seen.json()["allowed_actions"] == []
    assert seen.json()["management"]["webhook_route_key"] == mine["active"].webhook_route_key
