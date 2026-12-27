"""Real provider operations in ``provider_session`` (``services/provider_gateway.py``; T-INT-27).

On the real database (design.md §4.7): the session refuses to open inside a transaction (§3.3),
resolves the context (§4.8) and hands out the adapter. A ``ProviderAuthError`` in the block marks
the integration ``credentials_invalid`` once, with ``auth_invalid`` whatever the engine's reason
(H-4, which only the failure log keeps), a ``SYSTEM`` actor and the event
``integration.connection_status_changed`` (``origin=real_operation``), and the same error comes back
without a retry (RN-INT-21, RF-INT-13, Q-409, AC-INT-32); only if the set is still the version the
session read, so a later replacement is not overwritten. A successful operation changes nothing.
No credential value reaches a log, an event or the error (C-06). Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import structlog
from django.db import transaction
from django.db.transaction import TransactionManagementError
from rest_framework.exceptions import NotFound
from structlog.testing import capture_logs

from apps.common.audit.port import AuditActorKind, get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import (
    BaseAdapter,
    ErrorReason,
    Operation,
    ProviderAuthError,
    ProviderRef,
)
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import OperationRecord, world
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.auth_failure import (
    PROVIDER_AUTH_FAILURE_EVENT,
    report_provider_auth_error,
)
from apps.integrations.services.provider_gateway import provider_session
from apps.integrations.services.resolve_context import CONTEXT_RESOLVED_EVENT
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.engine.stubs import make_request
from tests.integrations.services.test_resolve_context import (
    new_integration,
    secrets_of,
    task_ctx,
)
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

CHANGED = IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED
NAME = "Cuenta 1"
# The reason stored for refused credentials, also in a real operation (H-4, design.md §4.7).
AUTH_INVALID = "auth_invalid"
CHARGE_REF = ProviderRef("fake-chg-desconocido")


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    with registry_override(FakeAdapter):
        yield


@pytest.fixture(autouse=True)
def empty_world() -> Iterator[None]:
    world.reset()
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


def connected(organization: Organization) -> Integration:
    return new_integration(
        organization, NAME, account_id="fake-acct-uno", connection_status="connected"
    )


def reloaded(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def auth_error() -> ProviderAuthError:
    return ProviderAuthError(provider_code="fake", provider_error_code="invalid_token")


def get_charge(ctx: TenantContext, integration: Integration) -> object:
    """``get_charge`` as a task of SPEC-06 runs it: under its tenant, in a session."""
    with (
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        return adapter.get_charge(CHARGE_REF)


def a_charge_of(name: str) -> ProviderRef:
    """A charge the provider has for the account of ``name``'s token, made outside any session."""
    made = fake(token=secrets_of(name)["api_token"]).create_charge(make_request())
    world.operations.clear()
    return made.provider_ref


def replaced_then_get_charge(
    ctx: TenantContext, integration: Integration, adapter: BaseAdapter
) -> object:
    """A replacement lands while the operation is in flight: the set is now version 2."""
    CredentialSet.objects.for_tenant(ctx).filter(integration=integration).update(version=2)
    return adapter.get_charge(CHARGE_REF)


# --- AC-INT-32 ---


def test_AC_INT_32_auth_error_marks_invalid_once_without_retry(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = connected(organization)
    ctx = task_ctx(organization)
    world.script(Operation.GET_CHARGE, auth_error())
    with capture_logs() as logs, pytest.raises(ProviderAuthError) as raised:
        get_charge(ctx, integration)

    # The operation fails with the same error; the adapter got that one call, nothing else.
    assert raised.value.reason is ErrorReason.PROVIDER_AUTH_ERROR
    assert world.operations == [
        OperationRecord(operation=Operation.GET_CHARGE, provider_ref=CHARGE_REF)
    ]
    row = reloaded(integration)
    assert row.connection_status == "credentials_invalid"
    assert row.connection_reason == AUTH_INVALID
    assert row.connection_checked_at is not None
    assert row.account_id == "fake-acct-uno"

    [event] = recorded.events
    assert event.action == CHANGED
    assert event.organization_id == organization.id
    assert event.actor.kind is AuditActorKind.SYSTEM
    assert event.actor.name == "provider_auth_error"
    assert event.metadata == {
        "integration_id": str(integration.pk),
        "from_status": "connected",
        "to_status": "credentials_invalid",
        "reason": AUTH_INVALID,
        "origin": "real_operation",
        "operation": Operation.GET_CHARGE.value,
    }
    [failure] = [log for log in logs if log["event"] == PROVIDER_AUTH_FAILURE_EVENT]
    assert failure["integration_id"] == str(integration.pk)
    assert failure["provider_code"] == "fake"
    assert failure["operation"] == Operation.GET_CHARGE.value
    assert failure["applied"] is True
    assert failure["reason"] == ErrorReason.PROVIDER_AUTH_ERROR.value  # the engine's, H-4
    [change] = [log for log in logs if log["event"] == "integrations.connection_status_changed"]
    assert change["from_status"] == "connected"
    assert change["to_status"] == "credentials_invalid"
    assert change["origin"] == "real_operation"
    assert change["reason"] == AUTH_INVALID

    # Nothing secret anywhere it went (C-06).
    texts = [repr(logs), repr(event), str(raised.value), repr(raised.value)]
    assert all(value not in text for value in secrets_of(NAME).values() for text in texts)

    # A second auth error on an integration already invalid fails the same, without a new event.
    world.script(Operation.GET_CHARGE, auth_error())
    with capture_logs() as logs, pytest.raises(ProviderAuthError):
        get_charge(ctx, integration)
    assert len(world.operations) == 2
    assert recorded.events == [event]
    assert reloaded(integration).connection_status == "credentials_invalid"
    [again] = [log for log in logs if log["event"] == PROVIDER_AUTH_FAILURE_EVENT]
    assert again["applied"] is True
    assert not [log for log in logs if log["event"] == "integrations.connection_status_changed"]


def test_AC_INT_32_engine_reason_goes_only_to_the_failure_log(recorded: RecordingSink) -> None:
    """Another reason of the engine: the row, the event and the status log still say
    ``auth_invalid``; only ``provider_auth_failure`` keeps the engine's (H-4, design.md §4.7)."""
    organization = new_org("A")
    integration = connected(organization)
    ctx = task_ctx(organization)
    engine_reason = ErrorReason.PROVIDER_REJECTED
    world.script(
        Operation.GET_CHARGE, ProviderAuthError(provider_code="fake", reason=engine_reason)
    )
    with capture_logs() as logs, pytest.raises(ProviderAuthError) as raised:
        get_charge(ctx, integration)

    assert raised.value.reason is engine_reason  # the same error comes back
    assert reloaded(integration).connection_reason == AUTH_INVALID
    [event] = recorded.events
    assert event.metadata["reason"] == AUTH_INVALID
    [failure] = [log for log in logs if log["event"] == PROVIDER_AUTH_FAILURE_EVENT]
    assert (failure["applied"], failure["reason"]) == (True, engine_reason.value)
    [change] = [log for log in logs if log["event"] == "integrations.connection_status_changed"]
    assert change["reason"] == AUTH_INVALID


@pytest.mark.parametrize("status", ["connected", "credentials_invalid"])
def test_AC_INT_32_success_does_not_change_status(status: str, recorded: RecordingSink) -> None:
    organization = new_org("A")
    reason = None if status == "connected" else AUTH_INVALID
    integration = new_integration(
        organization,
        NAME,
        account_id="fake-acct-uno",
        connection_status=status,
        connection_reason=reason,
    )
    before = reloaded(integration)
    ref = a_charge_of(NAME)
    ctx = task_ctx(organization)
    with (
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        result = adapter.get_charge(ref)

    assert result.provider_ref == ref
    assert world.operations == [OperationRecord(operation=Operation.GET_CHARGE, provider_ref=ref)]
    after = reloaded(integration)
    assert (after.connection_status, after.connection_reason, after.connection_checked_at) == (
        before.connection_status,
        before.connection_reason,
        before.connection_checked_at,
    )
    assert after.updated_at == before.updated_at
    assert recorded.events == []


def test_AC_INT_32_other_errors_do_not_change_status(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = connected(organization)
    ctx = task_ctx(organization)
    with (
        pytest.raises(ValueError, match="not the provider"),
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE),
    ):
        raise ValueError("not the provider")
    assert reloaded(integration).connection_status == "connected"
    assert recorded.events == []


# --- RN-INT-21 ---


def test_RN_INT_21_stale_version_does_not_overwrite(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = connected(organization)
    ctx = task_ctx(organization)
    world.script(Operation.GET_CHARGE, auth_error())
    with (
        capture_logs() as logs,
        pytest.raises(ProviderAuthError),
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        replaced_then_get_charge(ctx, integration, adapter)

    assert len(world.operations) == 1
    assert reloaded(integration).connection_status == "connected"
    assert recorded.events == []
    [failure] = [log for log in logs if log["event"] == PROVIDER_AUTH_FAILURE_EVENT]
    assert failure["applied"] is False


def test_RN_INT_21_report_of_another_organization_is_not_found(recorded: RecordingSink) -> None:
    organization, other = new_org("A"), new_org("B")
    integration = connected(organization)
    with pytest.raises(NotFound):
        report_provider_auth_error(
            task_ctx(other),
            integration.pk,
            credential_set_id=CredentialSet.objects.unscoped(PLATFORM)
            .get(integration=integration)
            .pk,
            version=1,
            reason=ErrorReason.PROVIDER_AUTH_ERROR,
            operation=Operation.GET_CHARGE,
        )
    assert reloaded(integration).connection_status == "connected"
    assert recorded.events == []


def test_RN_INT_21_report_is_the_audit_trigger_of_status_changes() -> None:
    assert AUDIT_TRIGGERS[CHANGED] is report_provider_auth_error


# --- RN-INT-05 (never inside a transaction, design.md §3.3) ---


def test_RN_INT_05_session_inside_atomic_raises(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = connected(organization)
    ctx = task_ctx(organization)
    with (
        capture_logs() as logs,
        pytest.raises(TransactionManagementError),
        tenant_scope(ctx),
        transaction.atomic(),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        adapter.get_charge(CHARGE_REF)

    # Refused before anything was read or decrypted: no context, no call to the provider.
    assert not [log for log in logs if log["event"] == CONTEXT_RESOLVED_EVENT]
    assert world.operations == []
    assert reloaded(integration).connection_status == "connected"
    assert recorded.events == []
