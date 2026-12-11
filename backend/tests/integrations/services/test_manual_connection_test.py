"""A connection test on demand (``services/test_connection.py``; T-INT-28).

On the real database (RF-INT-05, design.md §4.4): the stored set is tested outside any
transaction and its outcome applied by ``decide_manual_test`` (RN-INT-10, RN-INT-21, Q-406,
Q-425): ``CONNECTED`` → ``connected`` with the account and the check date, ``AUTH_INVALID`` →
``credentials_invalid``, ``UNREACHABLE`` and every other error of the taxonomy →
``connection_error`` with its ``reason``. Only a change of status is audited
(``integration.connection_status_changed``, ``origin=test``, Q-419 a)); every test is logged. The
adapter receives ``test_connection`` and nothing else (AC-INT-14). A result tested on a set that
was replaced meanwhile is discarded (``409 conflict``, RN-INT-10). A disconnected integration and
a suspended organization are refused before the provider is called (spec §10, Q-417 a)). No
credential value reaches a log, an event or an error (C-06). Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.db import transaction
from django.db.transaction import TransactionManagementError
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound
from structlog.testing import capture_logs

from apps.common.audit.port import AuditActor, get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import (
    ConnectionResult,
    ConnectionStatus,
    ErrorReason,
    Operation,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRateLimited,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.errors import InvalidTransition
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import OperationRecord, world
from apps.integrations.services import test_connection as service
from apps.integrations.services import writes
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.tenancy.locking import PLATFORM, add_member, new_org, user_ctx

pytestmark = pytest.mark.django_db

CHANGED = IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED
REJECTED = IntegrationsAuditAction.TRANSITION_REJECTED
TEST_LOG = "integrations.connection_test"
CHANGED_LOG = "integrations.connection_status_changed"
NAME = "Cuenta 1"
CONNECTION = Operation.TEST_CONNECTION
NOW = timezone.now()


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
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


def admin_of(organization: Organization, status: OrgStatus = OrgStatus.ACTIVE) -> TenantContext:
    return user_ctx(add_member(organization, f"admin-{uuid.uuid4().hex[:8]}", Role.ADMIN), status)


def run(ctx: TenantContext, integration: Integration) -> Integration:
    """As the route runs it: under the tenant the middleware sets."""
    with tenant_scope(ctx):
        return service.run_manual_connection_test(ctx, integration.pk)


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def connected(account_id: str) -> ConnectionStatus:
    return ConnectionStatus(ConnectionResult.CONNECTED, account_id=account_id)


def unreachable(reason: ErrorReason) -> ProviderUnavailable:
    """The fake that does not answer: the engine turns it into ``UNREACHABLE`` (T-ENG-17)."""
    return ProviderUnavailable(provider_code="fake", reason=reason)


def logs_of(logs: list[Any], event: str) -> list[Any]:
    return [entry for entry in logs if entry["event"] == event]


def assert_no_secret(*texts: object) -> None:
    text = "\n".join(str(each) for each in texts)
    assert all(value not in text for value in secrets_of(NAME).values())


# --- AC-INT-13 (and Q-425) ---

OUTCOMES = [
    pytest.param(connected("fake-acct-x"), "connected", None, id="connected"),
    pytest.param(
        ProviderAuthError(provider_code="fake"),
        "credentials_invalid",
        "auth_invalid",
        id="auth_invalid",
    ),
    pytest.param(
        ProviderUnavailable(provider_code="fake", reason=ErrorReason.PROVIDER_UNAVAILABLE),
        "connection_error",
        "provider_unavailable",
        id="unreachable_down",
    ),
    pytest.param(
        ProviderRateLimited(provider_code="fake"),
        "connection_error",
        "provider_rate_limited",
        id="unreachable_429",
    ),
    pytest.param(
        unreachable(ErrorReason.TIMEOUT), "connection_error", "timeout", id="unreachable_timeout"
    ),
    pytest.param(
        ProviderValidationError(provider_code="fake"),
        "connection_error",
        "provider_validation",
        id="Q425_validation",
    ),
    pytest.param(
        ProviderRejected(provider_code="fake"),
        "connection_error",
        "provider_rejected",
        id="Q425_rejected",
    ),
    pytest.param(
        ProviderNotFound(provider_code="fake"),
        "connection_error",
        "provider_not_found",
        id="Q425_not_found",
    ),
    pytest.param(
        ProviderUnknown(provider_code="fake"),
        "connection_error",
        "provider_unknown",
        id="Q425_unknown",
    ),
]


@pytest.mark.parametrize(("outcome", "status", "reason"), OUTCOMES)
def test_AC_INT_13_outcomes_update_status_and_event(
    outcome: Any, status: str, reason: str | None, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME)  # unverified, without an account
    ctx = admin_of(organization)
    world.script(CONNECTION, outcome)
    with capture_logs() as logs:
        result = run(ctx, integration)

    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == (status, reason)
    assert row.connection_checked_at is not None
    assert row.account_id == ("fake-acct-x" if status == "connected" else None)
    assert row.account_unconfirmed is False
    assert (result.connection_status, result.connection_reason) == (status, reason)
    assert result.connection_checked_at == row.connection_checked_at

    [event] = recorded.events
    assert event.action == CHANGED
    assert event.organization_id == organization.id
    assert event.actor == AuditActor.for_tenant_actor(ctx.actor)
    assert event.metadata == {
        "integration_id": str(integration.pk),
        "from_status": "unverified",
        "to_status": status,
        "reason": reason,
        "origin": "test",
        "operation": "manual",
    }
    [tested] = logs_of(logs, TEST_LOG)
    assert (tested["operation"], tested["integration_id"]) == ("manual", str(integration.pk))
    # The log keeps the engine's reason; the stored one is the module's (design.md §6.2).
    engine_reason = "provider_auth_error" if status == "credentials_invalid" else reason
    assert tested["reason"] == engine_reason
    [change] = logs_of(logs, CHANGED_LOG)
    assert (change["from_status"], change["to_status"], change["origin"]) == (
        "unverified",
        status,
        "test",
    )
    assert_no_secret(repr(logs), repr(event), repr(result.connection_reason))


def test_AC_INT_13_same_status_writes_reason_without_event(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(
        organization, NAME, connection_status="connection_error", connection_reason="timeout"
    )
    world.script(CONNECTION, ProviderRateLimited(provider_code="fake"))
    with capture_logs() as logs:
        run(admin_of(organization), integration)

    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == (
        "connection_error",
        "provider_rate_limited",
    )
    assert recorded.events == []  # Q-419 a): only a change of status is audited
    assert len(logs_of(logs, TEST_LOG)) == 1
    assert logs_of(logs, CHANGED_LOG) == []


def test_AC_INT_13_inactive_integration_is_tested(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME, status="inactive", deactivated_at=NOW)
    world.script(CONNECTION, connected("fake-acct-x"))
    run(admin_of(organization), integration)
    row = stored(integration)
    assert (row.status, row.connection_status) == ("inactive", "connected")


# --- AC-INT-14 ---


def test_AC_INT_14_only_test_connection_invoked_and_no_mutation(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME)
    ctx = admin_of(organization)
    run(ctx, integration)
    world.script(CONNECTION, unreachable(ErrorReason.TIMEOUT))  # the fake that does not answer
    run(ctx, integration)

    assert world.operations == [OperationRecord(operation=CONNECTION)] * 2
    assert not any(record.mutating or record.created for record in world.operations)
    row = stored(integration)
    assert (row.connection_status, row.connection_reason) == ("connection_error", "timeout")


# --- RN-INT-10 (a result of an older set is discarded) ---


def test_RN_INT_10_stale_result_discarded(
    recorded: RecordingSink, monkeypatch: pytest.MonkeyPatch
) -> None:
    organization = new_org("A")
    integration = new_integration(
        organization, NAME, account_id="fake-acct-uno", connection_status="connected"
    )
    before = stored(integration)
    real = writes.run_connection_test

    def replaced_meanwhile(*args: Any, **kwargs: Any) -> Any:
        outcome = real(*args, **kwargs)
        sets = CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk)
        sets.update(version=2)  # a replacement landed while the provider answered
        return outcome

    monkeypatch.setattr(writes, "run_connection_test", replaced_meanwhile)
    world.script(CONNECTION, ProviderAuthError(provider_code="fake"))
    with capture_logs() as logs, pytest.raises(APIException) as raised:
        run(admin_of(organization), integration)

    assert raised.value.status_code == 409
    assert raised.value.get_codes() == "conflict"
    after = stored(integration)
    assert (after.connection_status, after.connection_reason, after.connection_checked_at) == (
        before.connection_status,
        before.connection_reason,
        before.connection_checked_at,
    )
    assert recorded.events == []
    assert [entry["result"] for entry in logs_of(logs, TEST_LOG)] == ["auth_invalid", "stale"]


# --- Refused before calling the provider ---


def test_AC_INT_17_suspended_refuses_before_calling_provider(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME)
    with pytest.raises(OrganizationSuspended):
        run(admin_of(organization, OrgStatus.SUSPENDED), integration)
    assert world.operations == []
    assert stored(integration).connection_status == "unverified"
    assert recorded.events == []


def test_RN_INT_18_disconnected_is_invalid_transition(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(
        organization, NAME, status="disconnected", deactivated_at=NOW, disconnected_at=NOW
    )
    with pytest.raises(InvalidTransition):
        run(admin_of(organization), integration)
    assert world.operations == []
    [event] = recorded.events
    assert event.action == REJECTED
    assert event.metadata["integration_id"] == str(integration.pk)
    assert (event.metadata["status"], event.metadata["event"]) == (
        "disconnected",
        "test_connection",
    )


def test_AC_INT_10_other_organization_is_not_found(recorded: RecordingSink) -> None:
    integration = new_integration(new_org("A"), NAME)
    with pytest.raises(NotFound):
        run(admin_of(new_org("B")), integration)
    assert world.operations == []
    assert stored(integration).connection_status == "unverified"


def test_RN_INT_05_manual_test_inside_atomic_raises(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME)
    ctx = admin_of(organization)
    with (
        pytest.raises(TransactionManagementError),
        tenant_scope(ctx),
        transaction.atomic(),
    ):
        service.run_manual_connection_test(ctx, integration.pk)
    assert world.operations == []
