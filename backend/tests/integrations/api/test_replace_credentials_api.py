"""``PUT /api/integrations/{id}/credentials/`` (RF-INT-04, design.md §4.3, §6.1; T-INT-32).

The route of the service of T-INT-31 (``services/replace_credentials.py``), whose outcomes and
concurrency are tested there. Here, what the API adds: ``200`` with the integration as its manager
reads it plus ``connection_test{result, reason}``, never a credential (RN-INT-04); each refusal of
the service as its ``application/problem+json`` (design.md §6.2); a strict body, only
``credentials`` (``unknown_field``, nothing called); AC-INT-10, another organization's integration
is the ``404`` of one that does not exist; AC-INT-11, ``operator`` and ``viewer`` get ``403``;
AC-INT-17, a suspended organization gets ``409 organization_suspended``; RN-INT-22, a disconnected
one is ``409 invalid_transition``. In every refusal the provider is never called and the set is
kept. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.api import integration_actions
from apps.integrations.engine import ErrorReason, Operation, ProviderAuthError
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter, account_of
from apps.integrations.providers.fake.world import world
from apps.integrations.services.replace_credentials import CredentialsReplacedMeanwhile
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_webhook_key_regenerate import (
    member,
    no_cached_loggers,
    recorded,
)
from tests.integrations.services import test_lifecycle_deactivate_reactivate as lifecycle
from tests.integrations.services.test_manual_connection_test import connected, unreachable
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_integration_constraints import DISCONNECTED
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["no_cached_loggers", "recorded"]

CONNECTION = Operation.TEST_CONNECTION
NAME = "Cuenta 1"
ACCESS_NEW = "fake-cuenta-nueva"
HOOK_NEW = "fake-avisos-nuevo"
NEW_SET = {"api_token": ACCESS_NEW, "webhook_secret": HOOK_NEW}
X = "fake-acct-equis"


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def put(
    client: Client, user: User, organization_id: uuid.UUID, integration_id: Any, payload: Any
) -> Any:
    return client.put(
        f"/api/integrations/{integration_id}/credentials/",
        data=payload,
        content_type="application/json",
        headers=as_member(user, organization_id),
    )


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def version_of(integration: Integration) -> int:
    row = CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)
    return row.version


def connection_tests() -> int:
    return sum(1 for record in world.operations if record.operation is CONNECTION)


def errors_of(response: Any) -> dict[str, str]:
    return {error["field"]: error["code"] for error in response.json()["errors"]}


def assert_problem(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response["Content-Type"].startswith("application/problem+json")
    assert response.json()["code"] == code


def assert_no_secret(response: Any) -> None:
    text = response.content.decode()
    assert all(value not in text for value in [*NEW_SET.values(), *secrets_of(NAME).values()])


def assert_kept(integration: Integration, before: Integration) -> None:
    """Nothing written: the same set version and the same connection state."""
    row = stored(integration)
    assert version_of(integration) == 1
    assert (row.connection_status, row.account_id, row.connection_checked_at) == (
        before.connection_status,
        before.account_id,
        before.connection_checked_at,
    )


# --- RF-INT-04: the answer ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_RF_INT_04_replace_returns_integration_and_connection_test(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration = new_integration(org_a, NAME)

    response = put(client, member(org_a, role), org_a.id, integration.pk, {"credentials": NEW_SET})

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(integration.pk)
    assert body["connection_test"] == {"result": "connected", "reason": None}
    assert body["connection_status"] == "connected"
    assert "credentials" not in body
    management = body["management"]
    assert management["account_id"] == account_of(ACCESS_NEW)
    assert management["credentials"]["secret_fields"] == [
        {"name": "api_token", "configured": True},
        {"name": "webhook_secret", "configured": True},
    ]
    assert version_of(integration) == 2
    assert connection_tests() == 1
    assert_no_secret(response)


@pytest.mark.parametrize(
    ("outcome", "status", "code", "reason"),
    [
        pytest.param(unreachable(ErrorReason.TIMEOUT), 200, None, "timeout", id="unreachable"),
        pytest.param(
            ProviderAuthError(provider_code="fake"),
            400,
            "connection_test_failed",
            "auth_invalid",
            id="auth_invalid",
        ),
        pytest.param(connected("fake-acct-otra"), 409, "account_mismatch", None, id="mismatch"),
    ],
)
def test_RF_INT_04_service_outcomes_map_to_their_answers(
    client: Client,
    org_a: Organization,
    outcome: Any,
    status: int,
    code: str | None,
    reason: str | None,
) -> None:
    integration = new_integration(org_a, NAME, connection_status="connected", account_id=X)
    before = stored(integration)
    world.script(CONNECTION, outcome)

    response = put(
        client, member(org_a, Role.ADMIN), org_a.id, integration.pk, {"credentials": NEW_SET}
    )

    assert_no_secret(response)
    if code is None:
        assert response.status_code == status
        test = response.json()["connection_test"]
        assert test == {"result": "connection_error", "reason": reason}
        assert version_of(integration) == 2
        return
    assert_problem(response, status, code)
    assert response.json().get("reason") == reason
    assert_kept(integration, before)


def test_RN_INT_19_account_held_elsewhere_is_constant_409(
    client: Client, org_a: Organization
) -> None:
    org_b = new_org("B")
    holder = lifecycle.new_integration(org_b, "Cuenta de B", account=account_of(ACCESS_NEW))
    integration = new_integration(org_a, NAME)
    before = stored(integration)

    response = put(
        client, member(org_a, Role.OWNER), org_a.id, integration.pk, {"credentials": NEW_SET}
    )

    assert_problem(response, 409, "account_already_connected")
    text = response.content.decode()
    for value in (str(holder.pk), holder.name, str(org_b.id), account_of(ACCESS_NEW)):
        assert value not in text
    assert_kept(integration, before)


def test_RN_INT_06_changed_meanwhile_is_409_conflict(
    client: Client, org_a: Organization, monkeypatch: pytest.MonkeyPatch
) -> None:
    def changed(*args: object, **kwargs: object) -> Any:
        raise CredentialsReplacedMeanwhile()

    monkeypatch.setattr(integration_actions, "replace_credentials", changed)
    integration = new_integration(org_a, NAME)

    response = put(
        client, member(org_a, Role.OWNER), org_a.id, integration.pk, {"credentials": NEW_SET}
    )

    assert_problem(response, 409, "conflict")
    assert_no_secret(response)


# --- RN-INT-07 and the strict body ---


@pytest.mark.parametrize(
    ("payload", "errors"),
    [
        pytest.param(
            {"credentials": NEW_SET, "organization_id": "otra"},
            {"non_field_errors": "unknown_field"},
            id="unknown_key",
        ),
        pytest.param(
            {"credentials": NEW_SET, "name": "Otro nombre"},
            {"non_field_errors": "unknown_field"},
            id="name_is_not_replaced_here",
        ),
        pytest.param(
            {"credentials": {"api_token": "mal-formado"}},
            {"credentials.api_token": "invalid"},
            id="invalid_field",
        ),
    ],
)
def test_RN_INT_07_strict_body_and_fields_rejected_before_provider(
    client: Client, org_a: Organization, payload: Any, errors: dict[str, str]
) -> None:
    integration = new_integration(org_a, NAME)
    before = stored(integration)

    response = put(client, member(org_a, Role.OWNER), org_a.id, integration.pk, payload)

    assert_problem(response, 400, "validation_error")
    assert errors_of(response) == errors
    assert "mal-formado" not in response.content.decode()
    assert_no_secret(response)
    assert connection_tests() == 0
    assert_kept(integration, before)


@pytest.mark.parametrize("payload", [["no", "un", "objeto"], {}])
def test_RN_INT_07_body_without_credentials_object_is_rejected(
    client: Client, org_a: Organization, payload: Any
) -> None:
    integration = new_integration(org_a, NAME)

    response = put(client, member(org_a, Role.OWNER), org_a.id, integration.pk, payload)

    assert_problem(response, 400, "validation_error")
    assert connection_tests() == 0
    assert version_of(integration) == 1


# --- AC-INT-10: another organization ---


def test_AC_INT_10_replace_other_org_404(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    of_b = new_integration(new_org("B"), NAME)
    before = stored(of_b)
    owner = member(org_a, Role.OWNER)

    foreign = put(client, owner, org_a.id, of_b.pk, {"credentials": NEW_SET})
    missing = put(client, owner, org_a.id, uuid.uuid4(), {"credentials": NEW_SET})

    assert_problem(foreign, 404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert connection_tests() == 0
    assert_kept(of_b, before)
    assert recorded.events == []


# --- AC-INT-11: operator and viewer ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_cannot_replace(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)
    before = stored(integration)

    response = put(client, member(org_a, role), org_a.id, integration.pk, {"credentials": NEW_SET})

    assert_problem(response, 403, "forbidden")
    assert connection_tests() == 0
    assert_kept(integration, before)
    assert recorded.events == []


# --- AC-INT-17: suspended organization ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_17_suspended_rejects_replace(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)
    before = stored(integration)
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = put(client, user, org_a.id, integration.pk, {"credentials": NEW_SET})

    assert_problem(response, 409, "organization_suspended")
    assert connection_tests() == 0
    assert_kept(integration, before)
    assert recorded.events == []


# --- RN-INT-22: a disconnected one has no set to replace ---


def test_RN_INT_22_replace_disconnected_is_invalid_transition(
    client: Client, org_a: Organization
) -> None:
    integration = new_integration(org_a, NAME, **DISCONNECTED)

    response = put(
        client, member(org_a, Role.OWNER), org_a.id, integration.pk, {"credentials": NEW_SET}
    )

    assert_problem(response, 409, "invalid_transition")
    assert connection_tests() == 0
    assert not CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk)
    assert stored(integration).status == "disconnected"


# --- The route: only PUT ---


@pytest.mark.parametrize("method", ["get", "post", "patch", "delete"])
def test_RF_INT_04_credentials_route_only_accepts_put(
    client: Client, org_a: Organization, method: str
) -> None:
    integration = new_integration(org_a, NAME)
    send = getattr(client, method)

    response = send(
        f"/api/integrations/{integration.pk}/credentials/",
        content_type="application/json",
        headers=as_member(member(org_a, Role.OWNER), org_a.id),
    )

    assert response.status_code == 405
    assert version_of(integration) == 1
