"""``GET /api/branch-links/{id}/provider-pos/`` (RN-INT-12, design.md §6.1, §6.3; T-INT-40).

The POS of the link's Store at the provider, as ``[{ref, name}]``, to import one into a register
(``services/provider_lookup.py``). A link of another organization is the ``404`` of one that does
not exist (AC-INT-20); ``operator`` and ``viewer`` get ``403`` (AC-INT-11). An adapter without
``POS_MANAGEMENT``, a disconnected integration and a link without a Store never reach the
provider; its refusals are ``503`` with ``Retry-After`` or ``409 provider_rejected``. Q-444 a):
its limit is the one of ``provider-stores``, counted together per integration. Values are synthetic.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.engine import (
    ErrorReason,
    IntegrationError,
    Operation,
    ProviderAuthError,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.models import BranchLink
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_webhook_key_regenerate import member, no_cached_loggers, recorded
from tests.integrations.services.test_create_branch_link import (
    NAME,
    NO_POS,
    calls,
    fake_registered,
)
from tests.integrations.services.test_create_cash_register import link_to_store, provider_pos
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import INACTIVE, insert, new_branch
from tests.integrations.test_integration_constraints import DISCONNECTED
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

LIST = Operation.LIST_POS


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def pos(client: Client, user: User, organization_id: uuid.UUID, link_id: Any) -> Any:
    path = f"/api/branch-links/{link_id}/provider-pos/"
    return client.get(path, headers=as_member(user, organization_id))


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_RN_INT_12_only_the_pos_of_the_links_store_are_listed(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    link = link_to_store(org_a)
    other = link_to_store(org_a, "Norte", beside=link)
    ref = provider_pos(link, "Mostrador", key="uno")
    provider_pos(other, "De otro Store", key="dos")

    with capture_logs() as logs:
        response = pos(client, member(org_a, role), org_a.id, link.pk)

    assert (response.status_code, calls()) == (200, [LIST])
    assert response.json() == [{"ref": ref, "name": "Mostrador"}]
    assert recorded.events == []
    for value in (*secrets_of(NAME).values(), ref, "Mostrador"):
        assert value not in repr(logs)


def test_AC_INT_20_pos_of_a_link_of_other_org_404(client: Client, org_a: Organization) -> None:
    of_b, owner = link_to_store(new_org("B")), member(org_a, Role.OWNER)
    foreign = pos(client, owner, org_a.id, of_b.pk)
    missing = pos(client, owner, org_a.id, uuid.uuid4())
    assert (foreign.status_code, foreign.json()["code"]) == (404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert calls() == []


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_cannot_list_pos(
    client: Client, org_a: Organization, role: Role
) -> None:
    response = pos(client, member(org_a, role), org_a.id, link_to_store(org_a).pk)
    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert calls() == []


def test_AC_INT_17_suspended_organization_still_reads_pos(
    client: Client, org_a: Organization
) -> None:
    link, owner = link_to_store(org_a), member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)
    assert pos(client, owner, org_a.id, link.pk).status_code == 200


def test_RN_INT_12_pos_of_a_link_without_a_store_is_empty_without_calls(
    client: Client, org_a: Organization
) -> None:
    """Without a Store the provider would list every POS of the account."""
    provider_pos(link_to_store(org_a))
    integration = BranchLink.objects.unscoped(PLATFORM).get().integration
    link = insert(new_branch(org_a, "Sin Store"), integration)
    response = pos(client, member(org_a, Role.OWNER), org_a.id, link.pk)
    assert (response.status_code, response.json(), calls()) == (200, [], [])


def test_RN_INT_12_inactive_link_still_lists(client: Client, org_a: Organization) -> None:
    active = link_to_store(org_a)
    link = insert(
        new_branch(org_a, "Baja"), active.integration, store_ref="STORE-2",
        store_origin="imported", **INACTIVE,
    )  # fmt: skip
    response = pos(client, member(org_a, Role.OWNER), org_a.id, link.pk)
    assert (response.status_code, calls()) == (200, [LIST])


def test_RN_INT_12_pos_without_pos_management_409(client: Client, org_a: Organization) -> None:
    link, owner = link_to_store(org_a), member(org_a, Role.OWNER)
    bare = insert(new_branch(org_a, "Sin Store"), link.integration)
    with registry_override(NO_POS):
        for each in (link, bare):
            response = pos(client, owner, org_a.id, each.pk)
            assert response.status_code == 409
            assert response.json()["code"] == "capability_not_supported"
    assert calls() == []


def test_RN_INT_24_pos_of_a_disconnected_integration_409(
    client: Client, org_a: Organization
) -> None:
    integration = new_integration(org_a, NAME, **DISCONNECTED)
    link = insert(new_branch(org_a), integration, store_ref="STORE-1", store_origin="imported")
    response = pos(client, member(org_a, Role.OWNER), org_a.id, link.pk)
    assert response.status_code == 409
    assert response.json()["code"] == "integration_without_credentials"
    assert calls() == []


@pytest.mark.parametrize(
    ("raised", "reason"),
    [
        (ProviderUnavailable(provider_code="fake"), None),
        (
            ProviderUnknown(provider_code="fake", reason=ErrorReason.INVALID_PROVIDER_RESPONSE),
            None,
        ),
        (ProviderAuthError(provider_code="fake"), "auth_invalid"),
        (
            ProviderValidationError(provider_code="fake", reason=ErrorReason.TOO_MANY_RESOURCES),
            "too_many_resources",
        ),
    ],
    ids=lambda value: str(value),
)
def test_RN_INT_12_provider_refusal_of_the_list(
    client: Client, org_a: Organization, raised: IntegrationError, reason: str | None
) -> None:
    link = link_to_store(org_a)
    world.script(LIST, raised)
    response = pos(client, member(org_a, Role.ADMIN), org_a.id, link.pk)
    body = response.json()
    if reason is None:
        assert (response.status_code, body["code"]) == (503, "provider_unavailable")
        assert response.headers["Retry-After"] == "2"
        assert "detail" not in body
    else:
        assert (response.status_code, body["code"]) == (409, "provider_rejected")
    assert body.get("reason") == reason
    assert ErrorReason.INVALID_PROVIDER_RESPONSE.value not in response.content.decode()


# --- Q-444 a): one counter for the two lists ---


def test_Q_444_pos_and_stores_share_the_quota_of_the_integration(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE = "3/min"
    link, owner = link_to_store(org_a), member(org_a, Role.OWNER)
    beside = link_to_store(org_a, "Norte", beside=link)  # another link, the same integration
    stores = f"/api/integrations/{link.integration_id}/provider-stores/"
    headers = as_member(owner, org_a.id)

    assert client.get(stores, headers=headers).status_code == 200
    assert pos(client, owner, org_a.id, link.pk).status_code == 200
    assert pos(client, owner, org_a.id, beside.pk).status_code == 200
    world.operations.clear()
    throttled = pos(client, owner, org_a.id, link.pk)

    assert (throttled.status_code, throttled.json()["code"]) == (429, "throttled")
    assert throttled["Content-Type"].startswith("application/problem+json")
    assert int(throttled.headers["Retry-After"]) > 0
    assert client.get(stores, headers=headers).status_code == 429
    assert calls() == []
    # Another integration has its own, and reading the link is not limited.
    other = insert(
        new_branch(org_a, "Sur"), new_integration(org_a, "Cuenta 2"),
        store_ref="STORE-9", store_origin="imported",
    )  # fmt: skip
    assert pos(client, owner, org_a.id, other.pk).status_code == 200
    assert client.get(f"/api/branch-links/{link.pk}/", headers=headers).status_code == 200
