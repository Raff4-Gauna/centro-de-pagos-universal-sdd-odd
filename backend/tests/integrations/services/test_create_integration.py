"""Create an integration (``services/create_integration.py``, ``services/writes.py``; T-INT-24).

On the real database, with the ``FakeAdapter`` registered and its flag on: the body is checked
against the provider, the environment and the schema (field by field, then the adapter's
``validate_fields``) before any call (AC-INT-03, 04, 05), the connection test runs outside any
transaction, and the set is stored sealed with ``integration.created`` (AC-INT-01). No secret
reaches an error, an event nor a log (RN-INT-04). What each test outcome saves, the free name and
the account reservation are ``test_create_account_reservation.py``. Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator, MutableMapping
from typing import Any, ClassVar

import pytest
import structlog
from django.db import transaction
from django.db.transaction import TransactionManagementError
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import ValidationError
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.connection import Connected
from apps.integrations.domain.credential_cipher import Sealed, open_sealed
from apps.integrations.engine import (
    ConnectionStatus,
    FieldIssue,
    FieldSection,
    Operation,
    ProviderEnvironment,
)
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter, account_of
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.create_integration import CreatedIntegration, create_integration
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

NOW = timezone.now()

ACCESS_ONE = "fake-cuenta-uno"
ACCESS_TWO = "fake-cuenta-dos"
HOOK_VALUE = "fake-secret-avisos"


@pytest.fixture(autouse=True)
def fake_enabled(settings: SettingsWrapper) -> Iterator[None]:
    """The fake registered with its flag on, and an empty provider world."""
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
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


def create(ctx: TenantContext, **changes: Any) -> CreatedIntegration:
    """As a request runs it: under the tenant the middleware sets."""
    with tenant_scope(ctx):
        return create_integration(ctx, **body(**changes))


def integrations_of(organization: Organization) -> list[Integration]:
    return list(Integration.objects.unscoped(PLATFORM).filter(organization_id=organization.id))


def nothing_saved() -> bool:
    return (
        not Integration.objects.unscoped(PLATFORM).exists()
        and not CredentialSet.objects.unscoped(PLATFORM).exists()
    )


def connection_tests() -> int:
    return sum(1 for record in world.operations if record.operation is Operation.TEST_CONNECTION)


def error_codes(error: ValidationError) -> dict[str, list[str]]:
    detail = error.detail
    assert isinstance(detail, dict)
    return {
        key: [str(getattr(item, "code", None)) for item in value] for key, value in detail.items()
    }


def assert_no_secret(*texts: object) -> None:
    text = "\n".join(str(each) for each in texts)
    for secret in (ACCESS_ONE, ACCESS_TWO, HOOK_VALUE):
        assert secret not in text


def log_text(logs: list[MutableMapping[str, Any]]) -> str:
    return repr(logs)


# --- AC-INT-01 ---


def test_AC_INT_01_create_connected_sets_created_by_and_event(recorded: RecordingSink) -> None:
    organization = new_org("A")
    ctx = admin_of(organization)
    with capture_logs() as logs:
        created = create(ctx)

    assert created.outcome == Connected(account_of(ACCESS_ONE))
    stored = Integration.objects.unscoped(PLATFORM).get(pk=created.integration.pk)
    assert stored.organization_id == organization.id
    assert stored.created_by_id == ctx.actor.user_id  # type: ignore[union-attr]
    assert (stored.name, stored.provider_code, stored.environment) == ("Cuenta 1", "fake", "test")
    assert (stored.status, stored.connection_status) == ("active", "connected")
    assert stored.account_id == account_of(ACCESS_ONE)
    assert stored.connection_reason is None
    assert stored.connection_checked_at is not None
    assert stored.account_unconfirmed is False
    # Decimal, never float, stored as its text (C-02).
    assert stored.configuration == {"statement_label": "Kiosco", "amount_hint": "12.50"}

    credential_set = CredentialSet.objects.unscoped(PLATFORM).get(integration_id=stored.pk)
    assert credential_set.organization_id == organization.id
    assert credential_set.version == 1
    assert credential_set.updated_by_id == stored.created_by_id
    assert credential_set.secret_field_names == ["api_token", "webhook_secret"]
    assert credential_set.public_fields == {}
    assert ACCESS_ONE.encode() not in bytes(credential_set.ciphertext)
    sealed = Sealed(
        key_id=credential_set.key_id,
        format_version=credential_set.format_version,
        blob=bytes(credential_set.ciphertext),
    )
    opened = open_sealed(get_keyring(), organization.id, stored.pk, sealed)
    assert opened == {"api_token": ACCESS_ONE, "webhook_secret": HOOK_VALUE}

    [event] = recorded.events
    assert event.action == "integration.created"
    assert event.organization_id == organization.id
    assert event.metadata == {
        "integration_id": str(stored.pk),
        "provider_code": "fake",
        "environment": "test",
        "connection_status": "connected",
        "loaded_fields": ["amount_hint", "api_token", "statement_label", "webhook_secret"],
    }
    assert AUDIT_TRIGGERS[event.action] is create_integration  # type: ignore[index]

    [test_log] = [entry for entry in logs if entry["event"] == "integrations.connection_test"]
    assert test_log["operation"] == "create"
    assert (test_log["result"], test_log["reason"]) == ("connected", None)
    assert test_log["provider_code"] == "fake"
    assert test_log["integration_id"] is None
    assert isinstance(test_log["duration_ms"], int)
    assert_no_secret(log_text(logs), event)


def test_RN_INT_22_connection_test_never_inside_a_transaction() -> None:
    organization = new_org("A")
    ctx = admin_of(organization)
    with tenant_scope(ctx), transaction.atomic(), pytest.raises(TransactionManagementError):
        create_integration(ctx, **body())
    assert connection_tests() == 0
    assert nothing_saved()


# --- AC-INT-03, AC-INT-04 ---


def test_AC_INT_03_unregistered_provider_rejected(settings: SettingsWrapper) -> None:
    ctx = admin_of(new_org("A"))
    for provider_code in ("otro", 7, None):
        with pytest.raises(ValidationError) as error:
            create(ctx, provider_code=provider_code)
        assert list(error_codes(error.value)) == ["provider_code"]
    # Registered but with its flag off: the same answer (RNF-INT-07, AC-INT-26).
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): False}
    with pytest.raises(ValidationError) as error:
        create(ctx)
    assert error_codes(error.value) == {"provider_code": ["not_available"]}
    with registry_override(), pytest.raises(ValidationError) as error:
        create(ctx, provider_code="fake")
    assert error_codes(error.value) == {"provider_code": ["not_available"]}
    assert connection_tests() == 0
    assert nothing_saved()


@pytest.mark.parametrize(
    ("environment", "code"),
    [(None, "required"), ("staging", "invalid"), ("TEST", "invalid"), (1, "invalid")],
)
def test_AC_INT_04_missing_or_bad_environment_rejected(environment: object, code: str) -> None:
    ctx = admin_of(new_org("A"))
    with pytest.raises(ValidationError) as error:
        create(ctx, environment=environment)
    assert error_codes(error.value) == {"environment": [code]}
    assert connection_tests() == 0
    assert nothing_saved()


class SeenEnvironment(FakeAdapter):
    """Keeps the environment of the context it was built with."""

    seen: ClassVar[list[ProviderEnvironment]] = []

    def _test_connection(self) -> ConnectionStatus:
        type(self).seen.append(self.context.environment)
        return super()._test_connection()


def test_AC_INT_04_candidate_context_carries_the_environment() -> None:
    ctx = admin_of(new_org("A"))
    SeenEnvironment.seen.clear()
    with registry_override(SeenEnvironment):
        created = create(ctx, environment="production")
    assert SeenEnvironment.seen == [ProviderEnvironment.PRODUCTION]
    assert created.integration.environment == "production"


def test_AC_INT_04_environment_the_adapter_does_not_declare_rejected() -> None:
    only_test = type(
        "OnlyTest", (FakeAdapter,), {"environments": frozenset({ProviderEnvironment.TEST})}
    )
    ctx = admin_of(new_org("A"))
    with registry_override(only_test), pytest.raises(ValidationError) as error:
        create(ctx, environment="production")
    assert error_codes(error.value) == {"environment": ["invalid"]}
    assert connection_tests() == 0


# --- AC-INT-05 ---


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"credentials": {}}, {"credentials.api_token": ["required"]}),
        ({"credentials": {"api_token": ""}}, {"credentials.api_token": ["required"]}),
        ({"credentials": {"api_token": "no-es-fake"}}, {"credentials.api_token": ["invalid"]}),
        (
            {"configuration": {"statement_label": "x" * 23}},
            {"configuration.statement_label": ["invalid"]},
        ),
        ({"configuration": {"amount_hint": 1.5}}, {"configuration.amount_hint": ["invalid"]}),
        (
            {"configuration": {"otro_campo": 1, "Mal Nombre": 2}},
            {"configuration.otro_campo": ["unknown_field"], "configuration": ["unknown_field"]},
        ),
        ({"credentials": None}, {"credentials": ["invalid"]}),
        (
            {"configuration": {f"c{index}": 1 for index in range(33)}},
            {"configuration": ["too_large"]},
        ),
        (
            {
                "credentials": {"api_token": "fake-" + "a" * 60, "webhook_secret": "s" * 8000},
                "configuration": {"statement_label": "x" * 22, "otro": "y" * 8500},
            },
            {"non_field_errors": ["too_large"]},
        ),
        (
            {"name": "  ", "credentials": {"api_token": "no-es-fake"}},
            {"name": ["blank"], "credentials.api_token": ["invalid"]},
        ),
        ({"name": "n" * 121}, {"name": ["max_length"]}),
        ({"name": None}, {"name": ["required"]}),
        ({"name": 5}, {"name": ["invalid"]}),
    ],
)
def test_AC_INT_05_invalid_fields_never_call_test_connection(
    changes: dict[str, Any], expected: dict[str, list[str]], recorded: RecordingSink
) -> None:
    ctx = admin_of(new_org("A"))
    with capture_logs() as logs, pytest.raises(ValidationError) as error:
        create(ctx, **changes)
    assert error_codes(error.value) == expected
    assert connection_tests() == 0
    assert nothing_saved()
    assert recorded.events == []
    assert_no_secret(error.value, error.value.detail, log_text(logs))


def test_AC_INT_05_valid_optional_fields_left_out_are_not_stored() -> None:
    ctx = admin_of(new_org("A"))
    created = create(
        ctx, credentials={"api_token": ACCESS_ONE, "webhook_secret": ""}, configuration={}
    )
    credential_set = CredentialSet.objects.unscoped(PLATFORM).get(
        integration_id=created.integration.pk
    )
    assert credential_set.secret_field_names == ["api_token"]
    assert created.integration.configuration == {}


class CrossFieldFake(FakeAdapter):
    """A cross-field rule: a label is not accepted in production (only for this test)."""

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
        if section is FieldSection.CONFIGURATION and environment is ProviderEnvironment.PRODUCTION:
            return (FieldIssue(section, "statement_label"),)
        return ()


def test_AC_INT_05_field_issue_from_validate_fields_never_calls_test_connection(
    recorded: RecordingSink,
) -> None:
    ctx = admin_of(new_org("A"))
    CrossFieldFake.calls.clear()
    with registry_override(CrossFieldFake):
        with capture_logs() as logs, pytest.raises(ValidationError) as error:
            create(ctx, environment="production")
        assert error_codes(error.value) == {"configuration.statement_label": ["invalid"]}
        assert CrossFieldFake.calls == [FieldSection.CREDENTIALS, FieldSection.CONFIGURATION]
        assert connection_tests() == 0
        assert nothing_saved()
        assert recorded.events == []
        assert_no_secret(error.value.detail, log_text(logs))
        # A section that failed field by field never reaches the adapter's rule.
        CrossFieldFake.calls.clear()
        with pytest.raises(ValidationError):
            create(ctx, credentials={"api_token": "no-es-fake"})
        assert CrossFieldFake.calls == [FieldSection.CONFIGURATION]
        # The same body in test passes both checks and is created.
        created = create(ctx, environment="test")
    assert created.integration.connection_status == "connected"


def test_RN_INT_09_only_a_user_creates() -> None:
    organization = new_org("A")
    with pytest.raises(TypeError):
        create(system_ctx(organization.id))
    assert connection_tests() == 0
    assert nothing_saved()
