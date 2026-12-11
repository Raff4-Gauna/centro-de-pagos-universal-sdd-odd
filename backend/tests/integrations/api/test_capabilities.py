"""``GET /api/integrations/{id}/capabilities/`` (RF-INT-07, RN-INT-11; T-INT-23).

AC-INT-15: the answer is exactly the set the integration's adapter declares, read from the engine's
registry and never from the database (changing the declaration changes the answer). AC-INT-30:
every role of the organization reads it, ``operator`` and ``viewer`` included, also with the
organization suspended (``READ``). AC-INT-10: another organization's integration is the ``404`` of
one that does not exist.

Q-422 a): as in the representation (``api/representation.py``), a provider with its flag off keeps
its capabilities, and one out of the registry answers ``[]``. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.engine import Capability
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.test_integration_constraints import insert
from tests.tenancy.api.probe import add_member, as_member, constant_part, new_org, new_user
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

INTEGRATIONS = "/api/integrations/"
FAKE_FLAG = "INTEGRATIONS_PROVIDER_FAKE"


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers (see T-INT-13)."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def fake_on(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, FAKE_FLAG: True}
    with registry_override(FakeAdapter):
        yield


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def member(organization: Organization, role: Role) -> User:
    user = new_user(f"{role.value}-{uuid.uuid4().hex[:8]}")
    add_member(organization, user, role)
    return user


def capabilities(client: Client, user: User, org: Organization, integration_id: Any) -> Any:
    path = f"{INTEGRATIONS}{integration_id}/capabilities/"
    return client.get(path, headers=as_member(user, org.id))


def declared(adapter: type[FakeAdapter]) -> list[str]:
    return sorted(capability.value for capability in adapter.capabilities)


# --- AC-INT-15: exactly what the adapter declares ---


@pytest.mark.usefixtures("fake_on")
def test_AC_INT_15_capabilities_equal_adapter_declaration(
    client: Client, org_a: Organization, monkeypatch: pytest.MonkeyPatch
) -> None:
    integration = insert(org_a)
    owner = member(org_a, Role.OWNER)

    response = capabilities(client, owner, org_a, integration.pk)

    assert response.status_code == 200
    assert response.json() == {"capabilities": declared(FakeAdapter)}

    # From the adapter, never from the database: a new declaration is the new answer.
    narrower = frozenset({Capability.QR_PAYMENT, Capability.PAYMENT_STATUS})
    monkeypatch.setattr(FakeAdapter, "capabilities", narrower)

    response = capabilities(client, owner, org_a, integration.pk)

    assert response.json() == {"capabilities": ["payment_status", "qr_payment"]}


def test_AC_INT_15_flag_off_keeps_the_declaration(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, FAKE_FLAG: False}
    integration = insert(org_a)

    with registry_override(FakeAdapter):
        response = capabilities(client, member(org_a, Role.VIEWER), org_a, integration.pk)

    assert response.status_code == 200
    assert response.json() == {"capabilities": declared(FakeAdapter)}


def test_AC_INT_15_unregistered_provider_has_none(client: Client, org_a: Organization) -> None:
    """``config.settings.test`` registers no adapter: as the representation, ``[]`` (Q-422 a))."""
    integration = insert(org_a)

    response = capabilities(client, member(org_a, Role.VIEWER), org_a, integration.pk)

    assert response.status_code == 200
    assert response.json() == {"capabilities": []}


# --- AC-INT-30: every role ---


@pytest.mark.usefixtures("fake_on")
@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_30_viewer_gets_capabilities_200(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration = insert(org_a)

    response = capabilities(client, member(org_a, role), org_a, integration.pk)

    assert response.status_code == 200
    assert response.json() == {"capabilities": declared(FakeAdapter)}
    assert integration.webhook_route_key not in response.content.decode()


@pytest.mark.usefixtures("fake_on")
@pytest.mark.parametrize("role", list(Role))
def test_AC_INT_17_suspended_org_reads_capabilities(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration = insert(org_a)
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = capabilities(client, user, org_a, integration.pk)

    assert response.status_code == 200
    assert response.json() == {"capabilities": declared(FakeAdapter)}


# --- AC-INT-10: another organization's integration ---


@pytest.mark.usefixtures("fake_on")
def test_AC_INT_10_capabilities_other_org_404(client: Client, org_a: Organization) -> None:
    theirs: Integration = insert(new_org("B"))
    owner = member(org_a, Role.OWNER)

    foreign = capabilities(client, owner, org_a, theirs.pk)
    unknown = capabilities(client, owner, org_a, uuid.uuid4())

    assert (foreign.status_code, unknown.status_code) == (404, 404)
    assert foreign.json()["code"] == "not_found"
    assert constant_part(foreign) == constant_part(unknown)
    body = foreign.content.decode()
    assert str(theirs.pk) not in body
    assert "capabilities" not in foreign.json()
