"""Replace an integration's credentials (``services/replace_credentials.py``; T-INT-31).

On the real database (design.md §4.3): field checks and ``validate_fields`` before the provider,
``test_connection`` outside any transaction, ``decide_save`` (RN-INT-22, §4.2); a refusal keeps J1,
its state and account (AC-INT-31, AC-INT-37), an unreachable provider stores J2 unconfirmed
(AC-INT-45), sealed with the active key (AC-INT-44). Races: ``test_replace_concurrency.py``.
No value of a set reaches an error, an event or a log (C-06). Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, ClassVar

import pytest
import structlog
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import APIException, NotFound, ValidationError
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.credential_cipher import Sealed, open_sealed
from apps.integrations.engine import (
    ConnectionResult,
    ConnectionStatus,
    ErrorReason,
    FieldIssue,
    FieldSection,
    Operation,
    ProviderAuthError,
    ProviderEnvironment,
    ProviderNotFound,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.errors import InvalidTransition
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.services import replace_credentials as service
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.test_connection import run_manual_connection_test
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_reencrypt import K1, K2, use_keyring
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

REPLACED = IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REPLACED
CHANGED = IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED
REJECTED = IntegrationsAuditAction.TRANSITION_REJECTED
CONNECTION = Operation.TEST_CONNECTION
NAME = "Cuenta 1"
ACCOUNT_X = "fake-acct-equis"
ACCOUNT_Y = "fake-acct-ygriega"
NOW = timezone.now()
J2 = {"api_token": "fake-juego-dos", "webhook_secret": "fake-avisos-dos"}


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


def replace(ctx: TenantContext, integration: Integration, credentials: Any = None) -> Any:
    """As the route runs it: under the tenant the middleware sets."""
    values = dict(J2) if credentials is None else credentials
    with tenant_scope(ctx):
        return service.replace_credentials(ctx, integration.pk, credentials=values)


def connected_with_x(organization: Organization, **fields: Any) -> Integration:
    fields = {"account_id": ACCOUNT_X, "connection_status": "connected", **fields}
    return new_integration(organization, NAME, **fields)


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def stored_set(integration: Integration) -> CredentialSet:
    return CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)


def secrets_in(integration: Integration) -> dict[str, str]:
    row = stored_set(integration)
    sealed = Sealed(key_id=row.key_id, format_version=row.format_version, blob=row.ciphertext)
    return open_sealed(get_keyring(), integration.organization_id, integration.pk, sealed)


def connected(account_id: str) -> ConnectionStatus:
    return ConnectionStatus(ConnectionResult.CONNECTED, account_id=account_id)


def connection_tests() -> int:
    return sum(1 for record in world.operations if record.operation is CONNECTION)


def assert_no_secret(*texts: object) -> None:
    text = "\n".join(str(each) for each in texts)
    assert all(value not in text for value in [*J2.values(), *secrets_of(NAME).values()])


def state(row: Integration) -> tuple[object, ...]:
    fields = ("connection_reason", "connection_checked_at")
    return (*connection(row), *(getattr(row, field) for field in fields))


def connection(row: Integration) -> tuple[object, ...]:
    return (row.connection_status, row.account_id, row.account_unconfirmed)


def assert_j1_kept(integration: Integration, before: Integration) -> None:
    assert secrets_in(integration) == secrets_of(NAME)
    assert stored_set(integration).version == 1
    assert state(stored(integration)) == state(before)


def events_of(recorded: RecordingSink, action: IntegrationsAuditAction) -> list[Any]:
    return [event for event in recorded.events if event.action == action]


# --- AC-INT-31 (replacement, RN-INT-22, Q-425) ---

OUTCOMES = [
    # Refused: nothing saved, 400 connection_test_failed with its reason.
    pytest.param(ProviderAuthError(provider_code="fake"), None, "auth_invalid", id="auth_invalid"),
    pytest.param(ProviderRejected(provider_code="fake"), None, "provider_rejected", id="rejected"),
    pytest.param(
        ProviderValidationError(provider_code="fake"), None, "provider_validation", id="validation"
    ),
    pytest.param(
        ProviderNotFound(provider_code="fake"), None, "provider_not_found", id="not_found"
    ),
    # Saved: J2 with the state the test decided.
    pytest.param(
        ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT),
        "connection_error",
        "timeout",
        id="unreachable",
    ),
    pytest.param(
        ProviderUnknown(provider_code="fake"), "connection_error", "provider_unknown", id="unknown"
    ),
    pytest.param(connected(ACCOUNT_X), "connected", None, id="connected"),
]


@pytest.mark.parametrize(("outcome", "status", "reason"), OUTCOMES)
def test_AC_INT_31_replace_outcomes(
    outcome: Any, status: str | None, reason: str | None, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = connected_with_x(organization)
    before = stored(integration)
    ctx = admin_of(organization)
    world.script(CONNECTION, outcome)

    if status is None:
        with capture_logs() as logs, pytest.raises(APIException) as raised:
            replace(ctx, integration)
        assert raised.value.get_codes() == "connection_test_failed"
        assert getattr(raised.value, "problem_reason", None) == reason
        assert_j1_kept(integration, before)
        assert recorded.events == []  # no integration.credentials_replaced
        assert connection_tests() == 1
        assert_no_secret(repr(logs), raised.value.detail)
        return

    with capture_logs() as logs:
        result = replace(ctx, integration)
    row, credential_set = stored(integration), stored_set(integration)
    assert secrets_in(integration) == J2
    assert credential_set.version == 2
    assert credential_set.updated_by_id == ctx.actor.user_id  # type: ignore[union-attr]
    assert credential_set.secret_field_names == sorted(J2)
    # Q-430 a): the known account stays, unconfirmed if the test did not return it.
    assert connection(row) == (status, ACCOUNT_X, status == "connection_error")
    assert row.connection_reason == reason
    assert row.connection_checked_at is not None
    assert result.integration.connection_status == status
    assert connection_tests() == 1

    [replaced] = events_of(recorded, REPLACED)
    assert replaced.metadata == {"integration_id": str(integration.pk), "version": 2}
    changes = [event.metadata for event in events_of(recorded, CHANGED)]
    expected = {
        "integration_id": str(integration.pk),
        "from_status": "connected",
        "to_status": status,
        "reason": reason,
        "origin": "test",
        "operation": "replace",
    }
    # Q-419 a): only a change of status is audited.
    assert changes == ([] if status == "connected" else [expected])
    [tested] = [entry for entry in logs if entry["event"] == "integrations.connection_test"]
    assert (tested["operation"], tested["integration_id"]) == ("replace", str(integration.pk))
    assert_no_secret(repr(logs), repr(recorded.events), repr(result))


class CrossFieldFake(FakeAdapter):
    """A rule across the set: one value of ``webhook_secret`` is refused (only for this test)."""

    REFUSED: ClassVar[str] = "fake-avisos-prohibido"
    calls: ClassVar[list[FieldSection]] = []

    @classmethod
    def validate_fields(
        cls,
        section: FieldSection,
        values: Any,
        *,
        environment: ProviderEnvironment,
    ) -> tuple[FieldIssue, ...]:
        cls.calls.append(section)
        if section is FieldSection.CREDENTIALS and values.get("webhook_secret") == cls.REFUSED:
            return (FieldIssue(section, "webhook_secret"),)
        return ()


def test_AC_INT_31_replace_field_issue_from_validate_fields_keeps_j1_without_test_connection(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = connected_with_x(organization)
    before = stored(integration)
    ctx = admin_of(organization)
    CrossFieldFake.calls.clear()
    with registry_override(CrossFieldFake):
        with capture_logs() as logs, pytest.raises(ValidationError) as error:
            replace(ctx, integration, {**J2, "webhook_secret": CrossFieldFake.REFUSED})
        assert error.value.get_codes() == {"credentials.webhook_secret": ["invalid"]}
        assert CrossFieldFake.calls == [FieldSection.CREDENTIALS]
        # A set that fails field by field never reaches the adapter's rule.
        CrossFieldFake.calls.clear()
        with pytest.raises(ValidationError) as by_field:
            replace(ctx, integration, {"api_token": "no-es-fake"})
        assert by_field.value.get_codes() == {"credentials.api_token": ["invalid"]}
        assert CrossFieldFake.calls == []
    assert connection_tests() == 0
    assert_j1_kept(integration, before)
    assert recorded.events == []
    assert_no_secret(error.value.detail, repr(logs))


# --- AC-INT-37 (RN-INT-19, Q-423, Q-427) ---


def test_AC_INT_37_other_account_keeps_j1(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = connected_with_x(organization)
    before = stored(integration)
    world.script(CONNECTION, connected(ACCOUNT_Y))
    with pytest.raises(APIException) as raised:
        replace(admin_of(organization), integration)
    assert (raised.value.status_code, raised.value.get_codes()) == (409, "account_mismatch")
    assert ACCOUNT_Y not in str(raised.value.detail)
    assert_j1_kept(integration, before)
    assert recorded.events == []


def test_AC_INT_37_same_account_accepted(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = connected_with_x(
        organization,
        connection_status="connection_error",
        connection_reason="timeout",
        account_unconfirmed=True,
    )
    world.script(CONNECTION, connected(ACCOUNT_X))
    replace(admin_of(organization), integration)
    assert connection(stored(integration)) == ("connected", ACCOUNT_X, False)
    assert secrets_in(integration) == J2
    assert [event.action for event in recorded.events] == [REPLACED, CHANGED]


def test_RN_INT_19_account_taken_elsewhere_saves_nothing(recorded: RecordingSink) -> None:
    new_integration(new_org("B"), "Otra", account_id=ACCOUNT_Y, connection_status="connected")
    organization = new_org("A")
    integration = new_integration(organization, NAME)  # never had an account
    before = stored(integration)
    world.script(CONNECTION, connected(ACCOUNT_Y))
    with pytest.raises(APIException) as raised:
        replace(admin_of(organization), integration)
    assert (raised.value.status_code, raised.value.get_codes()) == (
        409,
        "account_already_connected",
    )
    assert (raised.value.__cause__, raised.value.__context__) == (None, None)
    assert_j1_kept(integration, before)
    assert recorded.events == []


# --- AC-INT-44 (the active key) ---


def test_AC_INT_44_new_replace_sealed_with_active_key(settings: SettingsWrapper) -> None:
    use_keyring(settings, "k1", k1=K1)
    organization = new_org("A")
    integration = connected_with_x(organization)
    assert stored_set(integration).key_id == "k1"
    use_keyring(settings, "k2", k1=K1, k2=K2)
    world.script(CONNECTION, connected(ACCOUNT_X))
    replace(admin_of(organization), integration)
    assert stored_set(integration).key_id == "k2"
    use_keyring(settings, "k2", k2=K2)  # without K1 the new set still opens
    assert secrets_in(integration) == J2


# --- AC-INT-45 (replacement: Q-430 a)) ---


def test_AC_INT_45_unreachable_replace_marks_unconfirmed() -> None:
    organization = new_org("A")
    integration = connected_with_x(organization)
    ctx = admin_of(organization)
    world.script(CONNECTION, ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT))
    replace(ctx, integration)
    assert connection(stored(integration)) == ("connection_error", ACCOUNT_X, True)
    assert secrets_in(integration) == J2

    world.script(CONNECTION, connected(ACCOUNT_Y))  # a later test with another account
    with tenant_scope(ctx), pytest.raises(APIException) as raised:
        run_manual_connection_test(ctx, integration.pk)
    assert raised.value.get_codes() == "account_mismatch"
    assert connection(stored(integration)) == ("connection_error", ACCOUNT_X, True)
    assert stored(integration).connection_reason == "account_mismatch"
    world.script(CONNECTION, connected(ACCOUNT_X))  # the known account confirms the new set
    with tenant_scope(ctx):
        run_manual_connection_test(ctx, integration.pk)
    assert connection(stored(integration)) == ("connected", ACCOUNT_X, False)


# --- Refused before calling the provider; who replaces ---


def test_AC_INT_17_suspended_or_other_organization_refused_before_provider(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = connected_with_x(organization)
    before = stored(integration)
    with pytest.raises(OrganizationSuspended):
        replace(admin_of(organization, OrgStatus.SUSPENDED), integration)
    with pytest.raises(NotFound):  # AC-INT-10: another organization's is not found
        replace(admin_of(new_org("B")), integration)
    with pytest.raises(TypeError):  # RN-INT-09: a user replaces (updated_by)
        replace(system_ctx(organization.id), integration)
    assert connection_tests() == 0
    assert_j1_kept(integration, before)
    assert recorded.events == []
    assert AUDIT_TRIGGERS[REPLACED] is service.replace_credentials


def test_RN_INT_22_replace_disconnected_is_invalid_transition(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(
        organization, NAME, status="disconnected", deactivated_at=NOW, disconnected_at=NOW
    )
    with pytest.raises(InvalidTransition):
        replace(admin_of(organization), integration)
    assert connection_tests() == 0
    assert not CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk)
    [event] = recorded.events
    assert event.action == REJECTED
    assert event.metadata["status"] == "disconnected"
    assert event.metadata["event"] == "replace_credentials"
