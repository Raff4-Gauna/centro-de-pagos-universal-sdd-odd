"""``POST /api/integrations/{id}/webhook-key/regenerate/`` (RN-INT-27, RF-INT-14; T-INT-13).

AC-INT-41: an ``owner`` or ``admin`` gets a new key in the body (``200 {webhook_route_key}``); the
lookup of SPEC-07 no longer finds the integration by the previous one and finds it by the new one,
in the same transaction as the event ``integration.webhook_key_regenerated``, which carries neither
key; neither key reaches the logs (``C-16``). AC-INT-11: ``operator`` and ``viewer`` get ``403``.
AC-INT-10: an integration of another organization is the ``404`` of one that does not exist.
AC-INT-12: a superuser/staff without membership gets the ``404`` of an unknown organization.
AC-INT-17: with the organization suspended it is ``409 organization_suspended``. In every refusal
the key stays and nothing is audited. Values are synthetic.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.models import Integration
from apps.integrations.selectors.webhook_routing import (
    RoutedIntegration,
    find_by_webhook_route_key,
)
from apps.integrations.services import webhook_key
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.tenancy.models import Organization
from tests.integrations.test_integration_constraints import DISCONNECTED, INACTIVE, insert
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

KEY_FIELD = "webhook_route_key"


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers.

    The same as ``tests/cross_tenant/conftest.py``: with ``cache_logger_on_first_use`` a logger
    keeps the processor list of its first call, and one cached here (``tenancy.access_denied``)
    would never reach a later ``capture_logs`` of ``tests/tenancy``.
    """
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


def regenerate(client: Client, user: User, organization_id: uuid.UUID, integration_id: Any) -> Any:
    path = f"/api/integrations/{integration_id}/webhook-key/regenerate/"
    return client.post(path, headers=as_member(user, organization_id))


def key_of(integration: Integration) -> str:
    rows = Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk)
    return str(rows.values_list(KEY_FIELD, flat=True).get())


# --- AC-INT-41: regenerate ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_41_regenerate_invalidates_previous_key(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = insert(org_a)
    previous = integration.webhook_route_key
    user = member(org_a, role)

    response = regenerate(client, user, org_a.id, integration.pk)

    assert response.status_code == 200
    assert response.json() == {KEY_FIELD: key_of(integration)}
    new = response.json()[KEY_FIELD]
    assert new != previous
    assert len(new) >= 43  # token_urlsafe(32): 256 bits, as at creation (RN-INT-27)
    assert find_by_webhook_route_key(previous) is None
    assert find_by_webhook_route_key(new) == RoutedIntegration(org_a.id, integration.pk)
    [event] = recorded.events
    assert event.action == IntegrationsAuditAction.INTEGRATION_WEBHOOK_KEY_REGENERATED
    assert (event.organization_id, event.actor.id) == (org_a.id, user.pk)
    assert event.metadata == {"integration_id": str(integration.pk)}
    for key in (previous, new):
        assert key not in repr(event)


@pytest.mark.parametrize("state", [INACTIVE, DISCONNECTED], ids=["inactive", "disconnected"])
def test_RN_INT_27_regenerate_in_any_status(
    client: Client, org_a: Organization, state: dict[str, Any], recorded: RecordingSink
) -> None:
    """design.md §6.1 refuses it only for role, organization and suspension: no transition."""
    integration = insert(org_a, **state)
    previous = integration.webhook_route_key

    response = regenerate(client, member(org_a, Role.ADMIN), org_a.id, integration.pk)

    assert response.status_code == 200
    assert key_of(integration) == response.json()[KEY_FIELD] != previous
    assert [event.action for event in recorded.events] == [
        IntegrationsAuditAction.INTEGRATION_WEBHOOK_KEY_REGENERATED
    ]


def test_AC_INT_41_keys_never_in_logs(
    client: Client,
    org_a: Organization,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    integration = insert(org_a)
    previous = integration.webhook_route_key
    owner, viewer = member(org_a, Role.OWNER), member(org_a, Role.VIEWER)
    caplog.set_level(logging.DEBUG)
    capsys.readouterr()

    refused = regenerate(client, viewer, org_a.id, integration.pk)
    response = regenerate(client, owner, org_a.id, integration.pk)

    assert (refused.status_code, response.status_code) == (403, 200)
    new = response.json()[KEY_FIELD]
    captured = capsys.readouterr()
    logged = captured.out + captured.err + caplog.text
    assert "/webhook-key/regenerate/" in logged  # the access log ran: the check is looking
    for key in (previous, new):
        assert key not in logged
        assert key not in refused.content.decode()


def test_RN_INT_27_regeneration_and_its_event_are_one_transaction(
    org_a: Organization, monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    """The event fails: the new key rolls back with it, and the previous one still routes."""
    integration = insert(org_a)
    previous = integration.webhook_route_key

    def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("audit down")

    monkeypatch.setattr(webhook_key, "record_event", broken)
    with pytest.raises(RuntimeError):
        webhook_key.regenerate_webhook_key(system_ctx(org_a.id), integration.pk)

    assert key_of(integration) == previous
    assert find_by_webhook_route_key(previous) == RoutedIntegration(org_a.id, integration.pk)


def test_RN_INT_17_regenerate_is_the_trigger_of_its_event() -> None:
    action = IntegrationsAuditAction.INTEGRATION_WEBHOOK_KEY_REGENERATED
    assert AUDIT_TRIGGERS[action] is webhook_key.regenerate_webhook_key


# --- AC-INT-11 / AC-INT-41: operator and viewer ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_41_operator_gets_403(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = insert(org_a)

    response = regenerate(client, member(org_a, role), org_a.id, integration.pk)

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"
    assert key_of(integration) == integration.webhook_route_key
    assert recorded.events == []


# --- AC-INT-10: another organization ---


def test_AC_INT_10_regenerate_other_org_404(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    org_b = new_org("B")
    of_b = insert(org_b)
    owner = member(org_a, Role.OWNER)

    foreign = regenerate(client, owner, org_a.id, of_b.pk)
    missing = regenerate(client, owner, org_a.id, uuid.uuid4())

    assert (foreign.status_code, foreign.json()["code"]) == (404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert key_of(of_b) == of_b.webhook_route_key
    assert recorded.events == []


# --- AC-INT-12: superuser or staff without membership ---


def test_AC_INT_12_superuser_without_membership_404(
    client: Client, org_a: Organization, monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    """``User`` has no such flags (Q-228): set them as if it did; the resolution must not look."""
    integration = insert(org_a)
    operator = member(new_org("C"), Role.OWNER)  # a member elsewhere, not of A
    unknown = regenerate(client, member(org_a, Role.OWNER), uuid.uuid4(), integration.pk)
    monkeypatch.setattr(User, "is_superuser", True, raising=False)
    monkeypatch.setattr(User, "is_staff", True, raising=False)

    response = regenerate(client, operator, org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (404, "organization_not_found")
    assert constant_part(response) == constant_part(unknown)
    assert key_of(integration) == integration.webhook_route_key
    assert recorded.events == []


# --- AC-INT-17: suspended organization ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_17_suspended_rejects_regenerate(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = insert(org_a)
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = regenerate(client, user, org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (409, "organization_suspended")
    assert key_of(integration) == integration.webhook_route_key
    assert find_by_webhook_route_key(integration.webhook_route_key) is not None
    assert recorded.events == []
