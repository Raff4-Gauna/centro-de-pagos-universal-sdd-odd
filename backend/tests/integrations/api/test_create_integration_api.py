"""``POST /api/integrations/`` (RF-INT-02, design.md §4.1, §6.1; T-INT-25).

AC-INT-01: an ``owner`` or ``admin`` creates an integration and gets ``201`` with the integration as
it reads (``management`` included) and ``connection_test{result, reason}``, the state the test
left; the secrets never come back (``credentials`` is write-only). AC-INT-02: ``organization_id``
in the body is ``unknown_field`` and nothing is created anywhere. AC-INT-11: ``operator`` and
``viewer`` get ``403``. AC-INT-17: with the organization suspended it is ``409
organization_suspended`` before any call to the provider. AC-INT-29: an account held by another
integration is ``409 account_already_connected`` with a constant body. RNF-INT-09: every refusal
is ``application/problem+json`` with its stable ``code``. Values are synthetic.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.engine import ErrorReason, Operation, ProviderAuthError, ProviderUnavailable
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter, account_of
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_webhook_key_regenerate import (
    member,
    no_cached_loggers,
    recorded,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import new_integration
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["no_cached_loggers", "recorded"]

URL = "/api/integrations/"
ACCESS_ONE = "fake-cuenta-alta"
HOOK_VALUE = "fake-secret-avisos-alta"
ACCESS_OWN = "fake-cuenta-propia"
SECRETS = (ACCESS_ONE, HOOK_VALUE)


@pytest.fixture(autouse=True)
def fake_enabled(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def body(**changes: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "provider_code": "fake",
        "name": "Cuenta 1",
        "environment": "test",
        "credentials": {"api_token": ACCESS_ONE, "webhook_secret": HOOK_VALUE},
        "configuration": {"statement_label": "Kiosco", "amount_hint": "12.50"},
    }
    payload.update(changes)
    return payload


def post(client: Client, user: User, organization_id: uuid.UUID, payload: Any) -> Any:
    return client.post(
        URL, data=payload, content_type="application/json", headers=as_member(user, organization_id)
    )


def integrations_of(organization: Organization) -> list[Integration]:
    return list(Integration.objects.unscoped(PLATFORM).filter(organization_id=organization.id))


def connection_tests() -> int:
    return sum(1 for record in world.operations if record.operation is Operation.TEST_CONNECTION)


def errors_of(response: Any) -> dict[str, str]:
    return {error["field"]: error["code"] for error in response.json()["errors"]}


def assert_problem(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response["Content-Type"].startswith("application/problem+json")
    assert response.json()["code"] == code


def assert_no_secret(*texts: str) -> None:
    for text in texts:
        for secret in SECRETS:
            assert secret not in text


# --- AC-INT-01 ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_01_post_returns_201_with_connection_test(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    user = member(org_a, role)

    response = post(client, user, org_a.id, body())

    assert response.status_code == 201
    payload = response.json()
    [stored] = integrations_of(org_a)
    assert payload["id"] == str(stored.pk)
    assert stored.created_by_id == user.pk
    assert (payload["name"], payload["provider_code"], payload["environment"]) == (
        "Cuenta 1",
        "fake",
        "test",
    )
    assert (payload["status"], payload["connection_status"]) == ("active", "connected")
    assert payload["connection_test"] == {"result": "connected", "reason": None}
    management = payload["management"]
    assert management["account_id"] == account_of(ACCESS_ONE)
    assert management["created_by_id"] == str(user.pk)
    assert management["configuration"] == {"statement_label": "Kiosco", "amount_hint": "12.50"}
    assert management["credentials"]["secret_fields"] == [
        {"name": "api_token", "configured": True},
        {"name": "webhook_secret", "configured": True},
    ]
    assert management["webhook_route_key"] == stored.webhook_route_key
    assert "credentials" not in payload
    assert_no_secret(response.content.decode())
    assert [event.action for event in recorded.events] == ["integration.created"]
    assert recorded.events[0].actor.id == user.pk


def test_AC_INT_01_unreachable_provider_is_saved_with_its_reason(
    client: Client, org_a: Organization
) -> None:
    world.script(
        Operation.TEST_CONNECTION,
        ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT),
    )

    response = post(client, member(org_a, Role.ADMIN), org_a.id, body())

    assert response.status_code == 201
    assert response.json()["connection_status"] == "connection_error"
    assert response.json()["connection_test"] == {"result": "connection_error", "reason": "timeout"}
    assert len(integrations_of(org_a)) == 1


def test_RN_INT_22_rejected_test_is_connection_test_failed(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    world.script(Operation.TEST_CONNECTION, ProviderAuthError(provider_code="fake"))

    response = post(client, member(org_a, Role.OWNER), org_a.id, body())

    assert_problem(response, 400, "connection_test_failed")
    assert response.json()["reason"] == "auth_invalid"
    assert response.json()["title"] == "La prueba de conexión falló"
    assert integrations_of(org_a) == []
    assert not CredentialSet.objects.unscoped(PLATFORM).exists()
    assert recorded.events == []
    assert_no_secret(response.content.decode())


def test_RN_INT_07_invalid_fields_name_the_field_never_the_value(
    client: Client, org_a: Organization
) -> None:
    bad = "otro-valor-mal-formado"
    payload = body(credentials={"api_token": bad, "extra": HOOK_VALUE}, provider_code="nada")

    response = post(client, member(org_a, Role.OWNER), org_a.id, payload)

    assert_problem(response, 400, "validation_error")
    assert errors_of(response) == {"provider_code": "not_available"}
    owner = member(org_a, Role.OWNER)
    response = post(client, owner, org_a.id, body(credentials={"api_token": bad}))
    assert errors_of(response) == {"credentials.api_token": "invalid"}
    assert bad not in response.content.decode()
    assert connection_tests() == 0
    assert integrations_of(org_a) == []


def test_RN_INT_07_body_that_is_not_an_object_is_rejected(
    client: Client, org_a: Organization
) -> None:
    response = post(client, member(org_a, Role.OWNER), org_a.id, ["no", "un", "objeto"])

    assert_problem(response, 400, "validation_error")
    assert connection_tests() == 0


def test_AC_INT_28_same_active_name_is_conflict(client: Client, org_a: Organization) -> None:
    owner = member(org_a, Role.OWNER)
    assert post(client, owner, org_a.id, body()).status_code == 201

    response = post(client, owner, org_a.id, body(credentials={"api_token": "fake-cuenta-otra"}))

    assert_problem(response, 409, "conflict")
    assert len(integrations_of(org_a)) == 1


# --- AC-INT-02 ---


def test_AC_INT_02_organization_id_in_body_is_unknown_field(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    org_b = new_org("B")
    payload = body(organization_id=str(org_b.id))

    response = post(client, member(org_a, Role.OWNER), org_a.id, payload)

    assert_problem(response, 400, "validation_error")
    assert errors_of(response) == {"non_field_errors": "unknown_field"}
    assert integrations_of(org_b) == []
    assert integrations_of(org_a) == []
    assert connection_tests() == 0
    assert recorded.events == []


# --- AC-INT-11 ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_viewer_cannot_create(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    response = post(client, member(org_a, role), org_a.id, body())

    assert_problem(response, 403, "forbidden")
    assert integrations_of(org_a) == []
    assert connection_tests() == 0
    assert recorded.events == []


# --- AC-INT-17 ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_17_suspended_rejects_create(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = post(client, user, org_a.id, body())

    assert_problem(response, 409, "organization_suspended")
    assert integrations_of(org_a) == []
    assert connection_tests() == 0
    assert recorded.events == []


# --- AC-INT-29 ---


def test_AC_INT_29_conflict_body_is_constant(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    org_b = new_org("B")
    account = account_of(ACCESS_ONE)
    held_by_b = new_integration(org_b, "Cuenta de B", account=account)
    owner = member(org_a, Role.OWNER)

    elsewhere = post(client, owner, org_a.id, body())

    assert_problem(elsewhere, 409, "account_already_connected")
    assert integrations_of(org_a) == []
    assert recorded.events == []
    held_by_a = new_integration(org_a, "Cuenta Y de A", account=account_of(ACCESS_OWN))
    at_home = post(client, owner, org_a.id, body(credentials={"api_token": ACCESS_OWN}))
    assert_problem(at_home, 409, "account_already_connected")
    assert integrations_of(org_a) == [held_by_a]

    assert constant_part(elsewhere) == constant_part(at_home)
    refusals = ((elsewhere, held_by_b, ACCESS_ONE), (at_home, held_by_a, ACCESS_OWN))
    for response, holder, token in refusals:
        text = response.content.decode()
        for value in (str(holder.pk), holder.name, str(holder.organization_id), token):
            assert value not in text
        assert account_of(token) not in text
    assert str(org_b.id) not in elsewhere.content.decode()


# --- RN-INT-04 / C-16: no secret in the logs ---


def test_RN_INT_04_secrets_never_in_logs(
    client: Client,
    org_a: Organization,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    capsys.readouterr()

    refused = post(client, member(org_a, Role.VIEWER), org_a.id, body())
    created = post(client, member(org_a, Role.OWNER), org_a.id, body())

    assert (refused.status_code, created.status_code) == (403, 201)
    captured = capsys.readouterr()
    logged = captured.out + captured.err + caplog.text
    assert "integrations.connection_test" in logged  # the logs ran: the check is looking
    assert_no_secret(logged, refused.content.decode(), created.content.decode())
