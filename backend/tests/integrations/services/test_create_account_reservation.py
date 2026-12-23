"""What decides whether a create is saved (``services/create_integration.py``; T-INT-24).

The connection test (AC-INT-31, RN-INT-22): a rejection saves nothing, an unreachable provider
saves the integration with ``connection_error``. The name, unique among the active integrations
of the organization (AC-INT-28, Q-426), checked before the test and decided by its constraint in a
race. And one account, one connection:
``provider_code`` + account + environment is unique in the whole platform among the integrations
with credentials (RN-INT-19, Q-403, Q-423): the unique index ``integration_account_reserved``
decides it, never a read of another organization (design.md §5.2). A create whose test returns a
taken account saves nothing and its error says nothing of where the account is (AC-INT-29); an
inactive integration keeps the reservation and a disconnected one frees it (AC-INT-38). Also: a
suspended organization is refused before any call (RN-INT-15), an adapter error outside the
taxonomy is logged without its message, and a JSON column keeps a ``Decimal`` as text (C-02).
Values are synthetic.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.engine import (
    ConnectionResult,
    ConnectionStatus,
    EngineConfigurationError,
    ErrorReason,
    FieldSchema,
    FieldSpec,
    FieldType,
    Operation,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.errors import (
    AccountAlreadyConnected,
    ConnectionTestFailed,
    IntegrationNameConflict,
)
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import account_of
from apps.integrations.providers.fake.world import world
from apps.integrations.services import create_integration as service
from apps.integrations.services import writes
from apps.integrations.services.integration_lifecycle import (
    deactivate_integration,
    disconnect_integration,
    reactivate_integration,
)
from apps.tenancy.models import Organization
from tests.integrations.services.test_create_integration import (
    ACCESS_TWO,
    NOW,
    assert_no_secret,
    connection_tests,
    create,
    fake_enabled,
    log_text,
    no_cached_loggers,
    nothing_saved,
    recorded,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import (
    admin_of,
    new_integration,
)
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

ACCESS_ONE = "fake-cuenta-x"
ACCESS_OWN = "fake-cuenta-y"
ACCOUNT = account_of(ACCESS_ONE)

__all__ = ["fake_enabled", "no_cached_loggers", "recorded"]


def integrations_of(organization: Organization) -> list[Integration]:
    return list(Integration.objects.unscoped(PLATFORM).filter(organization_id=organization.id))


def sets_of(organization: Organization) -> int:
    return CredentialSet.objects.unscoped(PLATFORM).filter(organization_id=organization.id).count()


def with_account(**changes: Any) -> dict[str, Any]:
    return {"credentials": {"api_token": ACCESS_ONE}, **changes}


def assert_says_nothing_of(
    error: AccountAlreadyConnected, holder: Integration, token: str = ACCESS_ONE
) -> None:
    text = "\n".join(
        [
            str(error),
            repr(error),
            str(error.detail),
            str(error.get_full_details()),
            str(vars(error)),
        ]
    )
    account = account_of(token)
    for value in (str(holder.pk), holder.name, str(holder.organization_id), account, token):
        assert value not in text
    assert error.__cause__ is None
    assert error.__context__ is None
    assert error.status_code == 409
    assert error.get_codes() == "account_already_connected"


def test_AC_INT_29_account_taken_elsewhere_rejected_without_details(
    recorded: RecordingSink,
) -> None:
    a, b = new_org("A"), new_org("B")
    ctx_a = admin_of(a)
    held_by_b = new_integration(b, "Cuenta de B", account=ACCOUNT)

    with pytest.raises(AccountAlreadyConnected) as error:
        create(ctx_a, **with_account())
    assert_says_nothing_of(error.value, held_by_b)
    assert integrations_of(a) == []
    assert sets_of(a) == 0
    assert recorded.events == []

    # The same when the integration with the account is of A itself (under another name).
    held_by_a = new_integration(a, "Cuenta Y de A", account=account_of(ACCESS_OWN))
    with pytest.raises(AccountAlreadyConnected) as again:
        create(ctx_a, credentials={"api_token": ACCESS_OWN})
    assert_says_nothing_of(again.value, held_by_a, ACCESS_OWN)
    assert integrations_of(a) == [held_by_a]

    # Inactive with its credentials, B's integration still holds X (Q-423).
    c, ctx_b = new_org("C"), system_ctx(b.id)
    with tenant_scope(ctx_b):
        deactivate_integration(ctx_b, held_by_b.pk)
    with pytest.raises(AccountAlreadyConnected) as inactive:
        create(admin_of(c), **with_account())
    assert_says_nothing_of(inactive.value, held_by_b)
    assert integrations_of(c) == []
    assert sets_of(c) == 0


def test_AC_INT_29_production_account_is_another_reservation() -> None:
    a, b = new_org("A"), new_org("B")
    new_integration(b, "Cuenta de B", account=ACCOUNT)  # X in test
    created = create(admin_of(a), **with_account(environment="production"))
    stored = Integration.objects.unscoped(PLATFORM).get(pk=created.integration.pk)
    assert (stored.account_id, stored.environment) == (ACCOUNT, "production")
    assert stored.connection_status == "connected"


def test_AC_INT_38_disconnect_frees_account_for_create() -> None:
    a, b = new_org("A"), new_org("B")
    ctx_a, ctx_b = admin_of(a), system_ctx(b.id)
    held_by_b = new_integration(b, "Cuenta de B", account=ACCOUNT)

    with tenant_scope(ctx_b):
        deactivate_integration(ctx_b, held_by_b.pk)
    with pytest.raises(AccountAlreadyConnected):
        create(ctx_a, **with_account())
    assert integrations_of(a) == []

    with tenant_scope(ctx_b):
        disconnect_integration(ctx_b, held_by_b.pk)
    created = create(ctx_a, **with_account())
    stored = Integration.objects.unscoped(PLATFORM).get(pk=created.integration.pk)
    assert (stored.organization_id, stored.account_id) == (a.id, ACCOUNT)
    assert stored.connection_status == "connected"
    # B's keeps its account, no longer reserved (Q-427).
    assert Integration.objects.unscoped(PLATFORM).get(pk=held_by_b.pk).account_id == ACCOUNT


# --- AC-INT-31 ---


@pytest.mark.parametrize(
    ("scripted", "saved"),
    [
        (ProviderAuthError(provider_code="fake"), ("auth_invalid", None)),
        (ProviderValidationError(provider_code="fake"), ("provider_validation", None)),
        (ProviderRejected(provider_code="fake"), ("provider_rejected", None)),
        (ProviderNotFound(provider_code="fake"), ("provider_not_found", None)),
        (
            ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT),
            (None, ("connection_error", "timeout", None)),
        ),
        (
            ProviderUnknown(provider_code="fake"),
            (None, ("connection_error", "provider_unknown", None)),
        ),
        (
            ConnectionStatus(ConnectionResult.CONNECTED, account_id="fake-acct-otra"),
            (None, ("connected", None, "fake-acct-otra")),
        ),
    ],
    ids=["auth", "validation", "rejected", "not_found", "unreachable", "unknown", "connected"],
)
def test_AC_INT_31_create_outcomes(
    scripted: Any, saved: tuple[str | None, Any], recorded: RecordingSink
) -> None:
    organization = new_org("A")
    ctx = admin_of(organization)
    world.script(Operation.TEST_CONNECTION, scripted)
    rejected_reason, state = saved
    with capture_logs() as logs:
        if rejected_reason is not None:
            with pytest.raises(ConnectionTestFailed) as error:
                create(ctx)
            assert error.value.problem_reason == rejected_reason
            assert error.value.status_code == 400
            assert nothing_saved()
            assert recorded.events == []
        else:
            created = create(ctx)
            [stored] = integrations_of(organization)
            assert stored.pk == created.integration.pk
            status, reason, account = state
            assert (stored.connection_status, stored.connection_reason) == (status, reason)
            assert stored.account_id == account
            assert stored.account_unconfirmed is False
            assert CredentialSet.objects.unscoped(PLATFORM).filter(integration=stored).count() == 1
            assert [event.action for event in recorded.events] == ["integration.created"]
            assert recorded.events[0].metadata["connection_status"] == status
    assert connection_tests() == 1
    [test_log] = [entry for entry in logs if entry["event"] == "integrations.connection_test"]
    assert test_log["operation"] == "create"
    assert_no_secret(log_text(logs))


# --- AC-INT-28 ---


def test_AC_INT_28_same_name_conflict_and_other_org_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    a, b = new_org("A"), new_org("B")
    ctx_a, ctx_b = admin_of(a), admin_of(b)
    first = create(ctx_a).integration
    second = create(ctx_a, name="Cuenta 2", credentials={"api_token": ACCESS_TWO})
    assert {each.name for each in integrations_of(a)} == {"Cuenta 1", "Cuenta 2"}

    for taken in ("Cuenta 1", "  cuenta 1 "):
        before = connection_tests()
        with pytest.raises(IntegrationNameConflict) as error:
            create(ctx_a, name=taken, credentials={"api_token": "fake-cuenta-tres"})
        assert error.value.status_code == 409
        assert error.value.get_codes() == "conflict"
        assert connection_tests() == before  # the free name is checked before calling the provider
    assert len(integrations_of(a)) == 2

    # Another organization may use the same name (and, in it, the name is stored trimmed).
    other = create(ctx_b, name="  Cuenta 1 ", credentials={"api_token": "fake-cuenta-b"})
    assert other.integration.name == "Cuenta 1"

    # An inactive one frees the name; reactivating it afterwards is refused, without changes.
    with tenant_scope(ctx_a):
        deactivate_integration(ctx_a, first.pk)
    replacement = create(ctx_a, credentials={"api_token": "fake-cuenta-tres"})
    assert replacement.integration.name == "Cuenta 1"
    with tenant_scope(ctx_a), pytest.raises(ValidationError):
        reactivate_integration(ctx_a, first.pk)
    assert Integration.objects.unscoped(PLATFORM).get(pk=first.pk).status == "inactive"
    assert second.integration.pk != replacement.integration.pk

    # Two creates racing past the check: the constraint decides, nothing is kept.
    monkeypatch.setattr(service, "name_is_free", lambda ctx, name: True)
    count = len(integrations_of(a))
    with pytest.raises(IntegrationNameConflict) as raced:
        create(ctx_a, credentials={"api_token": "fake-cuenta-cuatro"})
    assert raced.value.__cause__ is None
    assert raced.value.__context__ is None
    assert len(integrations_of(a)) == count
    assert CredentialSet.objects.unscoped(PLATFORM).count() == count + 1  # + B's


def test_AC_INT_28_other_integrity_error_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A constraint the service does not know (here the primary key) is a bug: it propagates."""
    a = new_org("A")
    existing = new_integration(new_org("B"), "Cuenta de B", account=None)
    seen: list[str | None] = []
    refused = writes.refused_constraint

    def spy(error: IntegrityError) -> str | None:
        seen.append(refused(error))
        return seen[-1]

    monkeypatch.setattr(service, "uuid", SimpleNamespace(uuid4=lambda: existing.pk))
    monkeypatch.setattr(writes, "refused_constraint", spy)
    with pytest.raises(IntegrityError):
        create(admin_of(a))
    assert seen == ["integrations_integration_pkey"]
    assert integrations_of(a) == []
    assert sets_of(a) == 0


def test_RN_INT_15_suspended_organization_never_calls_the_provider() -> None:
    organization = new_org("A")
    member_ctx = admin_of(organization)
    ctx = TenantContext(organization.id, OrgStatus.SUSPENDED, member_ctx.actor)
    with pytest.raises(OrganizationSuspended):
        create(ctx)
    assert connection_tests() == 0
    assert nothing_saved()


def test_RN_INT_04_unexpected_adapter_error_is_logged_without_its_message() -> None:
    ctx = admin_of(new_org("A"))
    world.script(Operation.TEST_CONNECTION, RuntimeError(ACCESS_ONE))
    with capture_logs() as logs, pytest.raises(RuntimeError):
        create(ctx)
    [test_log] = [entry for entry in logs if entry["event"] == "integrations.connection_test"]
    assert (test_log["result"], test_log["reason"]) == ("error", None)
    assert_no_secret(log_text(logs))
    assert nothing_saved()


def test_C_02_non_secret_decimal_is_stored_as_text() -> None:
    # The engine refuses a decimal in credentials (Q-329); storable is the net under it.
    with pytest.raises(EngineConfigurationError):
        FieldSchema(credentials=(FieldSpec("tope", FieldType.DECIMAL, "Tope", decimal_places=2),))
    specs = (FieldSpec("api_token", FieldType.STRING, "Token", secret=True),)
    values: dict[str, str | Decimal] = {"api_token": ACCESS_ONE, "tope": Decimal("1.50")}
    columns = writes.sealed_set_fields(
        uuid.uuid4(), uuid.uuid4(), specs, values, schema_version=1, now=NOW
    )
    assert columns["public_fields"] == {"tope": "1.50"}
    assert columns["secret_field_names"] == ["api_token"]
    assert writes.storable({"amount_hint": Decimal("12.50"), "max_items": 3}) == {
        "amount_hint": "12.50",
        "max_items": 3,
    }
