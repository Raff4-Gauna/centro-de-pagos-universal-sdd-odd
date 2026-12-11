"""``POST /api/integrations/{id}/test-connection/`` (RF-INT-05, design.md §6.1, §6.3; T-INT-29).

The route of the service of T-INT-28 (``services/test_connection.py``), whose outcomes are tested
there. Here, what the API adds: AC-INT-13, the answer is ``200 {connection_status,
connection_reason, connection_checked_at, account_id}`` with the normalized ``reason`` only, never
a credential nor the provider's body; AC-INT-14, a fake that does not answer (``UNREACHABLE``
with ``timeout``, never a real hang) answers ``connection_error`` and the adapter receives only
``test_connection``; AC-INT-10, another organization's integration is the ``404`` of one that does
not exist; AC-INT-11, ``operator`` and ``viewer`` get ``403``; AC-INT-12, a superuser or staff
without membership gets ``404 organization_not_found``; AC-INT-17 with Q-417 a), a suspended
organization gets ``409 organization_suspended``; RNF-INT-08, past
``INTEGRATIONS_CONNECTION_TEST_RATE`` per organization and integration it is ``429 throttled`` with
``Retry-After``, fail-open if the cache fails. In every refusal the provider is never called and
nothing changes. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.core.cache import cache
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper
from redis.exceptions import ConnectionError as RedisConnectionError

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.api.throttling import ConnectionTestThrottle
from apps.integrations.engine import ErrorReason, Operation, ProviderAuthError
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import OperationRecord, world
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_webhook_key_regenerate import member
from tests.integrations.services.test_manual_connection_test import connected, unreachable
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_integration_constraints import DISCONNECTED
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

CONNECTION = Operation.TEST_CONNECTION
NAME = "Cuenta 1"
RESULT_FIELDS = {"connection_status", "connection_reason", "connection_checked_at", "account_id"}
X, Y = "fake-acct-x", "fake-acct-y"


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    cache.clear()  # the throttle's history: every test starts with its whole quota
    with registry_override(FakeAdapter):
        yield
    world.reset()
    cache.clear()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """As in ``test_webhook_key_regenerate.py``: no logger cached before ``tests/tenancy``."""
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


def probe(client: Client, user: User, organization_id: uuid.UUID, integration_id: Any) -> Any:
    path = f"/api/integrations/{integration_id}/test-connection/"
    return client.post(path, headers=as_member(user, organization_id))


class BrokenCache:
    """A cache whose Redis is down: every read raises what the driver raises."""

    def get(self, *args: object, **kwargs: object) -> None:
        raise RedisConnectionError("cache down")

    def set(self, *args: object, **kwargs: object) -> None:
        raise RedisConnectionError("cache down")


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def assert_no_secret(response: Any) -> None:
    body = response.content.decode()
    assert all(value not in body for value in secrets_of(NAME).values())


# --- AC-INT-13: the answer ---


@pytest.mark.parametrize(
    ("outcome", "status", "reason", "account"),
    [
        pytest.param(connected(X), "connected", None, X, id="connected"),
        pytest.param(
            ProviderAuthError(provider_code="fake"),
            "credentials_invalid",
            "auth_invalid",
            None,
            id="auth_invalid",
        ),
        pytest.param(
            unreachable(ErrorReason.TIMEOUT), "connection_error", "timeout", None, id="timeout"
        ),
    ],
)
@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_13_response_has_normalized_reason_only(
    client: Client,
    org_a: Organization,
    role: Role,
    outcome: Any,
    status: str,
    reason: str | None,
    account: str | None,
) -> None:
    integration = new_integration(org_a, NAME)
    world.script(CONNECTION, outcome)

    response = probe(client, member(org_a, role), org_a.id, integration.pk)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == RESULT_FIELDS
    row = stored(integration)
    assert (body["connection_status"], body["connection_reason"]) == (status, reason)
    assert body["account_id"] == account == row.account_id
    assert body["connection_checked_at"] is not None
    assert row.connection_status == status
    assert_no_secret(response)


def test_AC_INT_13_account_mismatch_is_409_with_its_title(
    client: Client, org_a: Organization
) -> None:
    """Q-430 a): another account is ``409 account_mismatch``; the state is kept (design §4.2)."""
    integration = new_integration(org_a, NAME, connection_status="connected", account_id=X)
    world.script(CONNECTION, connected(Y))

    response = probe(client, member(org_a, Role.ADMIN), org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (409, "account_mismatch")
    assert response.json()["title"] == "Cuenta distinta"
    assert Y not in response.content.decode()
    assert stored(integration).connection_status == "connection_error"


def test_AC_INT_13_disconnected_is_invalid_transition(client: Client, org_a: Organization) -> None:
    integration = new_integration(org_a, NAME, **DISCONNECTED)

    response = probe(client, member(org_a, Role.OWNER), org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (409, "invalid_transition")
    assert world.operations == []


# --- AC-INT-14: a provider that does not answer ---


def test_AC_INT_14_hanging_fake_answers_within_timeout(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    """The ``UNREACHABLE(timeout)`` script: what the engine makes of a timeout (T-ENG-17)."""
    integration = new_integration(org_a, NAME)
    for _ in range(2):  # each scripted outcome answers one call
        world.script(CONNECTION, unreachable(ErrorReason.TIMEOUT))
    admin = member(org_a, Role.ADMIN)

    first = probe(client, admin, org_a.id, integration.pk)
    second = probe(client, admin, org_a.id, integration.pk)

    for response in (first, second):
        assert response.status_code == 200
        assert response.json()["connection_status"] == "connection_error"
        assert response.json()["connection_reason"] == "timeout"
    assert world.operations == [OperationRecord(operation=CONNECTION)] * 2
    assert not any(record.mutating or record.created for record in world.operations)


# --- AC-INT-10: another organization ---


def test_AC_INT_10_test_other_org_404(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    of_b = new_integration(new_org("B"), NAME)
    owner = member(org_a, Role.OWNER)

    foreign = probe(client, owner, org_a.id, of_b.pk)
    missing = probe(client, owner, org_a.id, uuid.uuid4())

    assert (foreign.status_code, foreign.json()["code"]) == (404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert world.operations == []
    assert stored(of_b).connection_status == of_b.connection_status
    assert recorded.events == []


# --- AC-INT-11: operator and viewer ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_cannot_test(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)

    response = probe(client, member(org_a, role), org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert world.operations == []
    assert stored(integration).connection_checked_at == integration.connection_checked_at
    assert recorded.events == []


# --- AC-INT-12: superuser or staff without membership ---


def test_AC_INT_12_superuser_without_membership_404(
    client: Client, org_a: Organization, monkeypatch: pytest.MonkeyPatch
) -> None:
    integration = new_integration(org_a, NAME)
    outsider = member(new_org("C"), Role.OWNER)
    unknown = probe(client, member(org_a, Role.OWNER), uuid.uuid4(), integration.pk)
    monkeypatch.setattr(User, "is_superuser", True, raising=False)
    monkeypatch.setattr(User, "is_staff", True, raising=False)

    response = probe(client, outsider, org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (404, "organization_not_found")
    assert constant_part(response) == constant_part(unknown)
    assert world.operations == []


# --- AC-INT-17: suspended organization (Q-417 a)) ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_17_suspended_rejects_test(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = probe(client, user, org_a.id, integration.pk)

    assert (response.status_code, response.json()["code"]) == (409, "organization_suspended")
    assert world.operations == []
    assert stored(integration).connection_status == integration.connection_status
    assert recorded.events == []


# --- RNF-INT-08: the throttle ---


def test_RNF_INT_08_throttle_returns_429_with_retry_after(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.INTEGRATIONS_CONNECTION_TEST_RATE = "2/min"
    integration, other = new_integration(org_a, NAME), new_integration(org_a, "Cuenta 2")
    admin = member(org_a, Role.ADMIN)
    for _ in range(3):
        world.script(CONNECTION, connected(X))

    answers = [probe(client, admin, org_a.id, integration.pk) for _ in range(3)]

    assert [response.status_code for response in answers] == [200, 200, 429]
    throttled = answers[2]
    assert throttled.json()["code"] == "throttled"
    assert int(throttled.headers["Retry-After"]) > 0
    assert len(world.operations) == 2  # the throttled one never reached the provider
    # The quota is per organization and integration: another one still has its own.
    world.reset()
    world.script(CONNECTION, connected(Y))
    assert probe(client, admin, org_a.id, other.pk).status_code == 200


def test_RNF_INT_08_default_rate_is_six_per_minute() -> None:
    from django.conf import settings

    assert settings.INTEGRATIONS_CONNECTION_TEST_RATE == "6/min"


def test_RNF_INT_08_refused_callers_spend_no_quota(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    """DRF checks permissions before throttles: a ``403`` never uses the integration's quota."""
    settings.INTEGRATIONS_CONNECTION_TEST_RATE = "1/min"
    integration = new_integration(org_a, NAME)
    viewer = member(org_a, Role.VIEWER)
    world.script(CONNECTION, connected(X))

    refused = [probe(client, viewer, org_a.id, integration.pk) for _ in range(2)]
    allowed = probe(client, member(org_a, Role.OWNER), org_a.id, integration.pk)

    assert [response.status_code for response in refused] == [403, 403]
    assert allowed.status_code == 200


def test_RNF_INT_08_throttle_fails_open_without_cache(
    client: Client, org_a: Organization, settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Like the platform's (D-06): a cache error lets the test through."""
    settings.INTEGRATIONS_CONNECTION_TEST_RATE = "1/min"
    integration = new_integration(org_a, NAME)
    admin = member(org_a, Role.ADMIN)
    for _ in range(2):
        world.script(CONNECTION, connected(X))

    monkeypatch.setattr(ConnectionTestThrottle, "cache", BrokenCache())
    answers = [probe(client, admin, org_a.id, integration.pk) for _ in range(2)]

    assert [response.status_code for response in answers] == [200, 200]
