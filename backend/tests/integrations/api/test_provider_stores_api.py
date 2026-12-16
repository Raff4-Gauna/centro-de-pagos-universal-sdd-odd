"""``GET /api/integrations/{id}/provider-stores/`` (RN-INT-23, Q-428, design.md §6.1; T-INT-38).

The Stores of the account at the provider, as ``[{ref, name}]``, to import one into a link
(``services/provider_lookup.py``). AC-INT-10: another organization's integration is the ``404`` of
one that does not exist. AC-INT-11: ``operator`` and ``viewer`` get ``403``. An adapter without
``POS_MANAGEMENT`` and a disconnected integration are ``409`` before any call; what the provider
refuses is ``503`` with ``Retry-After`` or ``409 provider_rejected``, without its data. A read: a
suspended organization keeps it. Q-444 a): past ``INTEGRATIONS_PROVIDER_LOOKUP_RATE`` per
organization and integration it is ``429 throttled`` with ``Retry-After``, apart from the quota of
the connection test, fail-open if the cache fails. Values are synthetic.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.db import connection
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.api.throttling import ProviderLookupThrottle
from apps.integrations.engine import (
    ErrorReason,
    IntegrationError,
    Operation,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRateLimited,
    ProviderStore,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_connection_test_api import BrokenCache
from tests.integrations.api.test_webhook_key_regenerate import member, no_cached_loggers, recorded
from tests.integrations.services.test_create_branch_link import (
    NAME,
    NO_POS,
    calls,
    fake_registered,
    provider_store,
)
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_integration_constraints import DISCONNECTED, INACTIVE
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

LIST = Operation.LIST_STORES


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def stores(client: Client, user: User, organization_id: uuid.UUID, integration_id: Any) -> Any:
    path = f"/api/integrations/{integration_id}/provider-stores/"
    return client.get(path, headers=as_member(user, organization_id))


def status_of(integration: Integration) -> str:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk).connection_status


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_RN_INT_23_stores_are_listed_with_ref_and_name(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration, user = new_integration(org_a, NAME), member(org_a, role)
    assert stores(client, user, org_a.id, integration.pk).json() == []
    ref = provider_store("Local del proveedor").value

    with capture_logs() as logs:
        response = stores(client, user, org_a.id, integration.pk)

    assert response.status_code == 200
    assert response.json() == [{"ref": ref, "name": "Local del proveedor"}]
    assert calls() == [LIST]
    assert recorded.events == []
    for value in (*secrets_of(NAME).values(), ref, "Local del proveedor"):
        assert value not in repr(logs)


def test_RN_INT_23_inactive_integration_still_lists(client: Client, org_a: Organization) -> None:
    """Q-431 b) is only for creating; its set is still there (design.md §4.6)."""
    integration = new_integration(org_a, NAME, **INACTIVE)
    response = stores(client, member(org_a, Role.OWNER), org_a.id, integration.pk)
    assert (response.status_code, calls()) == (200, [LIST])


def test_AC_INT_10_stores_of_other_org_404(client: Client, org_a: Organization) -> None:
    of_b = new_integration(new_org("B"), NAME)
    owner = member(org_a, Role.OWNER)
    foreign = stores(client, owner, org_a.id, of_b.pk)
    missing = stores(client, owner, org_a.id, uuid.uuid4())
    assert (foreign.status_code, foreign.json()["code"]) == (404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert calls() == []


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_cannot_list_stores(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration = new_integration(org_a, NAME)
    response = stores(client, member(org_a, role), org_a.id, integration.pk)
    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert calls() == []


def test_AC_INT_17_suspended_organization_still_reads_stores(
    client: Client, org_a: Organization
) -> None:
    """``integration.provider_lookup`` is ``READ`` (design.md §3.5)."""
    integration, owner = new_integration(org_a, NAME), member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)
    assert stores(client, owner, org_a.id, integration.pk).status_code == 200


@pytest.mark.parametrize("state", [{}, DISCONNECTED], ids=["active", "disconnected"])
def test_RN_INT_23_stores_without_pos_management_409(
    client: Client, org_a: Organization, state: dict[str, Any]
) -> None:
    integration = new_integration(org_a, NAME, **state)
    with registry_override(NO_POS), capture_logs() as logs:
        response = stores(client, member(org_a, Role.OWNER), org_a.id, integration.pk)
    assert (response.status_code, response.json()["code"]) == (409, "capability_not_supported")
    assert calls() == []
    # Nothing was decrypted for a list the adapter does not have.
    assert not [each for each in logs if each["event"] == "integrations.context_resolved"]


def test_RN_INT_24_stores_of_a_disconnected_integration_409(
    client: Client, org_a: Organization
) -> None:
    integration = new_integration(org_a, NAME, **DISCONNECTED)
    response = stores(client, member(org_a, Role.OWNER), org_a.id, integration.pk)
    body = response.json()
    assert (response.status_code, body["code"]) == (409, "integration_without_credentials")
    assert body["title"] == "Integración sin credenciales"
    assert "reason" not in body
    assert calls() == []


@pytest.mark.parametrize(
    ("raised", "reason"),
    [
        (ProviderUnavailable(provider_code="fake"), None),
        (ProviderRateLimited(provider_code="fake"), None),
        (
            ProviderUnknown(provider_code="fake", reason=ErrorReason.INVALID_PROVIDER_RESPONSE),
            None,
        ),
        (ProviderAuthError(provider_code="fake"), "auth_invalid"),
        (
            ProviderValidationError(provider_code="fake", reason=ErrorReason.TOO_MANY_RESOURCES),
            "too_many_resources",
        ),
        (ProviderNotFound(provider_code="fake"), "provider_not_found"),
    ],
    ids=lambda value: str(value),
)
def test_RN_INT_23_provider_refusal_of_the_list(
    client: Client,
    org_a: Organization,
    recorded: RecordingSink,
    raised: IntegrationError,
    reason: str | None,
) -> None:
    integration = new_integration(org_a, NAME)
    world.script(LIST, raised)

    response = stores(client, member(org_a, Role.ADMIN), org_a.id, integration.pk)

    assert response["Content-Type"].startswith("application/problem+json")
    body = response.json()
    if reason is None:
        assert (response.status_code, body["code"]) == (503, "provider_unavailable")
        assert response.headers["Retry-After"] == "2"
        assert "detail" not in body
    else:
        assert (response.status_code, body["code"]) == (409, "provider_rejected")
    assert body.get("reason") == reason
    assert ErrorReason.INVALID_PROVIDER_RESPONSE.value not in response.content.decode()
    # Refused credentials are marked by ``provider_session`` (RN-INT-21); nothing else is.
    is_auth = isinstance(raised, ProviderAuthError)
    assert (status_of(integration) == "credentials_invalid") is is_auth
    assert len(recorded.events) == int(is_auth)


@pytest.mark.django_db(transaction=True)
def test_RN_INT_23_provider_is_called_outside_a_transaction(
    client: Client, org_a: Organization
) -> None:
    seen: list[bool] = []

    class Watched(FakeAdapter):
        def _list_stores(self) -> tuple[ProviderStore, ...]:
            seen.append(connection.in_atomic_block)
            return super()._list_stores()

    integration = new_integration(org_a, NAME)
    with registry_override(Watched):
        response = stores(client, member(org_a, Role.OWNER), org_a.id, integration.pk)
    assert (response.status_code, seen) == (200, [False])


# --- Q-444 a): its own limit ---


def test_Q_444_lookup_past_its_rate_is_429_without_calls(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE = "2/min"
    integration, other = new_integration(org_a, NAME), new_integration(org_a, "Cuenta 2")
    owner, admin = member(org_a, Role.OWNER), member(org_a, Role.ADMIN)

    # The quota is the integration's, not the user's.
    answers = [stores(client, user, org_a.id, integration.pk) for user in (owner, admin, owner)]

    assert [response.status_code for response in answers] == [200, 200, 429]
    throttled = answers[2]
    assert throttled["Content-Type"].startswith("application/problem+json")
    assert throttled.json()["code"] == "throttled"
    assert int(throttled.headers["Retry-After"]) > 0
    assert calls() == [LIST, LIST]
    assert stores(client, owner, org_a.id, other.pk).status_code == 200


def test_Q_444_default_rate_is_thirty_per_minute() -> None:
    from django.conf import settings

    assert settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE == "30/min"


def test_Q_444_lookup_and_connection_test_count_apart(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.INTEGRATIONS_CONNECTION_TEST_RATE = "1/min"
    settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE = "1/min"
    integration, owner = new_integration(org_a, NAME), member(org_a, Role.OWNER)
    path = f"/api/integrations/{integration.pk}/test-connection/"
    lookups = [stores(client, owner, org_a.id, integration.pk).status_code for _ in range(2)]
    tests = [client.post(path, headers=as_member(owner, org_a.id)).status_code for _ in range(2)]
    assert (lookups, tests) == ([200, 429], [200, 429])


def test_Q_444_refused_callers_spend_no_quota(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE = "1/min"
    integration, viewer = new_integration(org_a, NAME), member(org_a, Role.VIEWER)
    refused = [stores(client, viewer, org_a.id, integration.pk).status_code for _ in range(2)]
    allowed = stores(client, member(org_a, Role.OWNER), org_a.id, integration.pk)
    assert (refused, allowed.status_code) == ([403, 403], 200)


def test_Q_444_another_organization_does_not_spend_the_quota(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    """B asking for A's integration gets its ``404``s from a counter of its own."""
    settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE = "1/min"
    integration, org_b = new_integration(org_a, NAME), new_org("B")
    stranger = member(org_b, Role.OWNER)
    assert stores(client, stranger, org_b.id, integration.pk).status_code == 404
    owner = member(org_a, Role.OWNER)
    assert stores(client, owner, org_a.id, integration.pk).status_code == 200


def test_Q_444_lookup_fails_open_without_cache(
    client: Client, org_a: Organization, settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE = "1/min"
    integration, owner = new_integration(org_a, NAME), member(org_a, Role.OWNER)
    monkeypatch.setattr(ProviderLookupThrottle, "cache", BrokenCache())
    answers = [stores(client, owner, org_a.id, integration.pk).status_code for _ in range(2)]
    assert answers == [200, 200]
