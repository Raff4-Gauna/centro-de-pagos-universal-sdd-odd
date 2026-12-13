"""Reactivate a disconnected integration with a new set (``integration_lifecycle.py``; T-INT-34).

On the real database (design.md §4.3, Q-427): the set is checked field by field and then by
``validate_fields`` before ``test_connection``, which runs outside any transaction; ``decide_save``
decides with the account the integration kept (RN-INT-22, §4.2). A refusal leaves it disconnected,
without a set, with its account and without events. Races: ``test_reactivate_concurrency.py``. No
value of a set reaches an error, an event or a log (C-06). Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import (
    ErrorReason,
    FieldSection,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRejected,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.errors import InvalidTransition
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.services import integration_lifecycle as service
from apps.integrations.services import writes
from apps.integrations.services.test_connection import run_manual_connection_test
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_manual_connection_test import admin_of, unreachable
from tests.integrations.services.test_replace_credentials import (
    ACCOUNT_X,
    ACCOUNT_Y,
    CONNECTION,
    J2,
    NAME,
    CrossFieldFake,
    connected,
    connection,
    connection_tests,
    fake_registered,
    no_cached_loggers,
    recorded,
    secrets_in,
    stored,
    stored_set,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

_A = IntegrationsAuditAction
NOW = timezone.now()
INACTIVE: dict[str, Any] = {"status": "inactive", "deactivated_at": NOW}
J3 = {"api_token": "fake-juego-tres", "webhook_secret": "fake-avisos-tres"}


def disconnected(organization: Organization, name: str = NAME, **fields: Any) -> Integration:
    """Disconnected as the service leaves it: its account kept, unverified, no set (Q-425)."""
    state = {"status": "disconnected", "deactivated_at": NOW, "disconnected_at": NOW}
    return new_integration(organization, name, **{"account_id": ACCOUNT_X, **state, **fields})


def reactivate(ctx: TenantContext, integration: Integration, credentials: Any = J2) -> Integration:
    """As the route runs it: under the tenant the middleware sets."""
    with tenant_scope(ctx):
        return service.reactivate_with_credentials(ctx, integration.pk, credentials=credentials)


def set_exists(integration: Integration) -> bool:
    sets = CredentialSet.objects.unscoped(PLATFORM)
    return sets.filter(integration_id=integration.pk).exists()


def assert_still_disconnected(before: Integration) -> None:
    after = stored(before)
    fields = [field.attname for field in Integration._meta.concrete_fields]
    assert [getattr(after, name) for name in fields] == [getattr(before, name) for name in fields]
    assert after.status == "disconnected"
    assert not set_exists(before)


def assert_no_secret(*texts: object) -> None:
    text = "\n".join(str(each) for each in texts)
    assert all(value not in text for value in [*J2.values(), *J3.values()])


def meanwhile(monkeypatch: pytest.MonkeyPatch, change: Callable[[], object]) -> None:
    """Runs ``change`` once, when the next connection test has its answer: before step 4."""
    real, pending = writes.run_connection_test, [change]

    def tested(*args: Any, **kwargs: Any) -> Any:
        outcome = real(*args, **kwargs)
        if pending:
            pending.pop()()
        return outcome

    monkeypatch.setattr(writes, "run_connection_test", tested)


def refused(ctx: TenantContext, integration: Integration) -> APIException:
    with pytest.raises(APIException) as raised:
        reactivate(ctx, integration)
    assert (raised.value.__cause__, raised.value.__context__) == (None, None)
    assert_no_secret(raised.value.detail)
    return raised.value


# --- AC-INT-33 (reactivate) ---


def test_AC_INT_33_reactivate_without_set_rejected(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = stored(disconnected(organization))
    ctx = admin_of(organization)
    with pytest.raises(ValidationError) as empty:
        reactivate(ctx, integration, None)
    with tenant_scope(ctx), pytest.raises(ValidationError) as missing:
        service.reactivate_integration(ctx, integration.pk)
    for raised in (empty, missing):
        assert raised.value.get_codes() == {"credentials": ["required"]}
    assert connection_tests() == 0
    assert_still_disconnected(integration)
    assert recorded.events == []


def test_AC_INT_33_reactivate_same_account_active(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = disconnected(organization)
    ctx = admin_of(organization)
    world.script(CONNECTION, connected(ACCOUNT_X))

    with capture_logs() as logs:
        result = reactivate(ctx, integration)

    row, credential_set = stored(integration), stored_set(integration)
    assert (result.status, row.status) == ("active", "active")
    assert (row.deactivated_at, row.disconnected_at) == (None, None)
    assert connection(row) == ("connected", ACCOUNT_X, False)
    assert row.connection_checked_at is not None
    assert secrets_in(integration) == J2
    assert credential_set.version == 1
    assert credential_set.updated_by_id == ctx.actor.user_id  # type: ignore[union-attr]
    assert connection_tests() == 1
    reactivated, changed = recorded.events
    entity = {"integration_id": str(integration.pk)}
    assert reactivated.action == _A.INTEGRATION_REACTIVATED
    assert reactivated.metadata == {**entity, "with_new_credentials": True}
    assert changed.action == _A.INTEGRATION_CONNECTION_STATUS_CHANGED
    assert changed.metadata == {
        **entity,
        "from_status": "unverified",
        "to_status": "connected",
        "reason": None,
        "origin": "test",
        "operation": "reactivate",
    }
    names = [entry["event"] for entry in logs]
    assert "integrations.connection_test" in names
    assert "integrations.connection_status_changed" in names
    assert_no_secret(repr(logs), repr(recorded.events), repr(result))


def test_AC_INT_33_reactivate_field_issue_from_validate_fields_never_calls_test_connection(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = stored(disconnected(organization))
    ctx = admin_of(organization)
    CrossFieldFake.calls.clear()
    with registry_override(CrossFieldFake):
        with capture_logs() as logs, pytest.raises(ValidationError) as rule:
            reactivate(ctx, integration, {**J2, "webhook_secret": CrossFieldFake.REFUSED})
        assert rule.value.get_codes() == {"credentials.webhook_secret": ["invalid"]}
        assert CrossFieldFake.calls == [FieldSection.CREDENTIALS]
        # A set that fails field by field never reaches the adapter's rule.
        CrossFieldFake.calls.clear()
        with pytest.raises(ValidationError) as by_field:
            reactivate(ctx, integration, {"api_token": "no-es-fake"})
        assert by_field.value.get_codes() == {"credentials.api_token": ["invalid"]}
        assert CrossFieldFake.calls == []
    assert connection_tests() == 0
    assert_still_disconnected(integration)
    assert recorded.events == []
    assert CrossFieldFake.REFUSED not in f"{rule.value.detail}{logs}"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ProviderAuthError, "auth_invalid"),
        (ProviderValidationError, "provider_validation"),
        (ProviderRejected, "provider_rejected"),
        (ProviderNotFound, "provider_not_found"),
    ],
)
def test_AC_INT_33_rejected_test_stays_disconnected(
    error: Any, reason: str, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = stored(disconnected(organization))
    world.script(CONNECTION, error(provider_code="fake"))
    raised = refused(admin_of(organization), integration)
    assert raised.get_codes() == "connection_test_failed"
    assert getattr(raised, "problem_reason", None) == reason
    assert_still_disconnected(integration)
    assert recorded.events == []


@pytest.mark.parametrize("state", [{}, INACTIVE], ids=["active", "inactive"])
def test_RN_INT_18_new_set_on_one_not_disconnected_is_invalid_transition(
    state: dict[str, Any], recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = new_integration(organization, NAME, **state)
    before, own_set = stored(integration), secrets_in(integration)
    with pytest.raises(InvalidTransition):
        reactivate(admin_of(organization), integration)
    assert connection_tests() == 0
    assert (stored(integration).status, stored(integration).updated_at) == (
        before.status,
        before.updated_at,
    )
    assert secrets_in(integration) == own_set
    [event] = recorded.events
    assert event.action == _A.TRANSITION_REJECTED
    assert event.metadata["status"] == before.status
    assert event.metadata["event"] == "reactivate_with_credentials"


# --- AC-INT-42 (RN-INT-19, Q-427) ---


def test_AC_INT_42_other_account_stays_disconnected(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = stored(disconnected(organization))
    world.script(CONNECTION, connected(ACCOUNT_Y))
    raised = refused(admin_of(organization), integration)
    assert (raised.status_code, raised.get_codes()) == (409, "account_mismatch")
    assert ACCOUNT_Y not in str(raised.detail)
    assert_still_disconnected(integration)
    assert recorded.events == []


@pytest.mark.parametrize(
    "outcome", [connected(ACCOUNT_X), unreachable(ErrorReason.TIMEOUT)], ids=["ok", "unreachable"]
)
def test_AC_INT_42_account_taken_elsewhere_rejected_without_details(
    outcome: Any, recorded: RecordingSink
) -> None:
    organization, other = new_org("A"), new_org("B")
    integration = stored(disconnected(organization))
    holder = new_integration(
        other, "Cuenta de B", account_id=ACCOUNT_X, connection_status="connected"
    )
    world.script(CONNECTION, outcome)
    raised = refused(admin_of(organization), integration)
    assert (raised.status_code, raised.get_codes()) == (409, "account_already_connected")
    for value in (holder.pk, holder.name, other.id, other.name, ACCOUNT_X):
        assert str(value) not in str(raised.detail)
    assert_still_disconnected(integration)
    assert recorded.events == []


def test_AC_INT_42_free_account_reserved_again() -> None:
    organization, other = new_org("A"), new_org("B")
    integration = disconnected(organization)
    world.script(CONNECTION, connected(ACCOUNT_X))
    reactivate(admin_of(organization), integration)
    assert connection(stored(integration)) == ("connected", ACCOUNT_X, False)
    of_b = stored(disconnected(other, "Cuenta de B"))  # the same account, not reserved
    world.script(CONNECTION, connected(ACCOUNT_X))
    raised = refused(admin_of(other), of_b)
    assert raised.get_codes() == "account_already_connected"
    assert_still_disconnected(of_b)


def test_RN_INT_19_never_known_account_is_the_unknown_account_case() -> None:
    organization = new_org("A")
    first = disconnected(organization, "Cuenta 1", account_id=None)
    second = disconnected(organization, "Cuenta 2", account_id=None)
    ctx = admin_of(organization)
    world.script(CONNECTION, ProviderUnknown(provider_code="fake"))
    reactivate(ctx, first)
    assert connection(stored(first)) == ("connection_error", None, False)
    world.script(CONNECTION, connected(ACCOUNT_Y))
    reactivate(ctx, second)
    assert connection(stored(second)) == ("connected", ACCOUNT_Y, False)


# --- AC-INT-45 (reactivate, Q-430 a)) ---


def test_AC_INT_45_unreachable_reactivation_marks_unconfirmed() -> None:
    organization = new_org("A")
    integration = disconnected(organization)
    ctx = admin_of(organization)
    world.script(CONNECTION, unreachable(ErrorReason.TIMEOUT))
    reactivate(ctx, integration)
    assert stored(integration).status == "active"
    assert connection(stored(integration)) == ("connection_error", ACCOUNT_X, True)
    assert stored(integration).connection_reason == "timeout"
    assert secrets_in(integration) == J2

    world.script(CONNECTION, connected(ACCOUNT_Y))  # another account does not confirm it
    with tenant_scope(ctx), pytest.raises(APIException):
        run_manual_connection_test(ctx, integration.pk)
    assert connection(stored(integration)) == ("connection_error", ACCOUNT_X, True)
    world.script(CONNECTION, connected(ACCOUNT_X))
    with tenant_scope(ctx):
        run_manual_connection_test(ctx, integration.pk)
    assert connection(stored(integration)) == ("connected", ACCOUNT_X, False)


# --- AC-INT-28 (Q-426) ---


def test_AC_INT_28_reactivate_disconnected_with_taken_name(
    recorded: RecordingSink, monkeypatch: pytest.MonkeyPatch
) -> None:
    organization = new_org("A")
    integration = stored(disconnected(organization))
    late = stored(disconnected(organization, "Cuenta 2", account_id=ACCOUNT_Y))
    new_integration(organization, NAME.upper())
    ctx = admin_of(organization)
    raised = refused(ctx, integration)
    assert raised.get_codes() == {"name": ["taken"]}
    assert connection_tests() == 0  # found before the provider is called
    assert_still_disconnected(integration)

    # Taken while the set was tested: the constraint decides.
    meanwhile(monkeypatch, lambda: new_integration(organization, "cuenta 2"))
    world.script(CONNECTION, connected(ACCOUNT_Y))
    assert refused(ctx, late).get_codes() == {"name": ["taken"]}
    assert connection_tests() == 1
    assert_still_disconnected(late)
    assert recorded.events == []


# --- Refused before calling the provider; who reactivates ---


def test_AC_INT_17_suspended_or_other_organization_refused_before_provider(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = stored(disconnected(organization))
    with pytest.raises(OrganizationSuspended):
        reactivate(admin_of(organization, OrgStatus.SUSPENDED), integration)
    with pytest.raises(NotFound):  # AC-INT-10: another organization's is not found
        reactivate(admin_of(new_org("B")), integration)
    with pytest.raises(TypeError):  # RN-INT-09: a user reactivates (updated_by)
        reactivate(system_ctx(organization.id), integration)
    assert connection_tests() == 0
    assert_still_disconnected(integration)
    assert recorded.events == []
