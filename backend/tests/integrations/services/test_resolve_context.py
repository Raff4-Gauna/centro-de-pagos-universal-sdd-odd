"""Resolve an integration's provider context (``services/resolve_context.py``; T-INT-26).

RF-INT-08 on the real database (design.md §4.8): the ``IntegrationContext`` carries the
integration's environment and account, the decrypted secret fields together with the non-secret
ones of the ``credentials`` section, and the configuration with its decimals as ``Decimal``
(AC-INT-04). With another organization's context nothing is decrypted (AC-INT-16); a copied
ciphertext does not open (RN-INT-05); a system task resolves for a suspended organization and an
inactive integration (AC-INT-17, AC-INT-18, RN-INT-15); a rotation never stops the resolution
(AC-INT-44). No decrypted value reaches a log, an exception or a ``repr`` (C-06). The keys and
values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
import structlog
from django.db import transaction
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import NotFound
from structlog.testing import capture_logs

from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus, SystemReason, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.locks import system_context
from apps.integrations.domain.credential_cipher import (
    CredentialDecryptError,
    CredentialKeyUnavailable,
    seal,
)
from apps.integrations.engine import (
    FieldSchema,
    FieldSpec,
    FieldType,
    IntegrationContext,
    ProviderEnvironment,
)
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.services import resolve_context
from apps.integrations.services.reencrypt import reencrypt_credentials
from apps.integrations.services.resolve_context import (
    CIPHER_KEY_MISSING_EVENT,
    CONTEXT_RESOLVED_EVENT,
    IntegrationWithoutCredentials,
    resolve_integration_context,
)
from apps.tenancy.models import Organization
from apps.tenancy.services.platform_org import Operator
from tests.fakes.engine import registry_override
from tests.integrations.services.test_reencrypt import K1, K2, use_keyring
from tests.tenancy.locking import PLATFORM, add_member, new_org, system_ctx

pytestmark = pytest.mark.django_db

NOW = timezone.now()
OPERATOR = Operator(email="operator@hub.test", os_user="ops")
ACCESS_VALUE = "fake-token-uno"
HOOK_VALUE = "fake-hook-uno"
CLIENT_VALUE = "cliente-publico-uno"


class PublicFieldFake(FakeAdapter):
    """The fake with one non-secret field in ``credentials`` (only for these tests)."""

    field_schema = FieldSchema(
        credentials=(
            *FakeAdapter.field_schema.credentials,
            FieldSpec("client_id", FieldType.STRING, "Cliente", required=False),
        ),
        configuration=FakeAdapter.field_schema.configuration,
        branch_link=FakeAdapter.field_schema.branch_link,
    )


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    with registry_override(FakeAdapter):
        yield


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


def secrets_of(name: str) -> dict[str, str]:
    return {"api_token": f"{ACCESS_VALUE}-{name}", "webhook_secret": f"{HOOK_VALUE}-{name}"}


def new_integration(
    organization: Organization,
    name: str = "Cuenta 1",
    *,
    public: dict[str, Any] | None = None,
    **fields: Any,
) -> Integration:
    """An integration of ``organization`` with a set sealed by the keyring active now."""
    member = add_member(organization, f"owner-{uuid.uuid4().hex[:8]}", Role.OWNER)
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        integration = Integration.objects.for_tenant(ctx).create(
            provider_code="fake",
            name=name,
            environment=fields.pop("environment", "test"),
            created_by_id=member.user_id,
            **fields,
        )
        if integration.status != "disconnected":
            secrets = secrets_of(name)
            sealed = seal(get_keyring(), organization.id, integration.id, secrets)
            CredentialSet.objects.for_tenant(ctx).create(
                integration=integration,
                version=1,
                key_id=sealed.key_id,
                format_version=sealed.format_version,
                ciphertext=sealed.blob,
                public_fields=public or {},
                secret_field_names=sorted(secrets),
                credentials_updated_at=NOW,
                updated_by_id=member.user_id,
            )
    return integration


def resolve(ctx: TenantContext, integration: Integration) -> IntegrationContext:
    """As a task runs it: under the tenant of its context."""
    with tenant_scope(ctx):
        return resolve_integration_context(ctx, integration.pk, operation="test_connection")


def task_ctx(organization: Organization) -> TenantContext:
    """The context a webhook task builds: the status the organization has now."""
    return system_context(organization.id, SystemReason.WEBHOOK)


def no_secret_in(text: str, name: str) -> bool:
    return all(value not in text for value in secrets_of(name).values())


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    """The integrations whose set was decrypted, as ``open_sealed`` was called."""
    calls: list[uuid.UUID] = []
    real = resolve_context.open_sealed

    def spy(
        keyring: Any, organization_id: uuid.UUID, integration_id: uuid.UUID, sealed: Any
    ) -> dict[str, str]:
        calls.append(integration_id)
        return real(keyring, organization_id, integration_id, sealed)

    monkeypatch.setattr(resolve_context, "open_sealed", spy)
    return calls


# --- AC-INT-04 ---


@pytest.mark.parametrize("environment", list(ProviderEnvironment))
def test_AC_INT_04_context_carries_environment(environment: ProviderEnvironment) -> None:
    organization = new_org("A")
    integration = new_integration(organization, environment=environment.value)
    context = resolve(task_ctx(organization), integration)
    assert context.environment is environment
    assert context.integration_id == integration.pk
    assert context.organization_id == organization.id


def test_AC_INT_04_context_carries_account_id_and_public_credential_fields() -> None:
    organization = new_org("A")
    integration = new_integration(
        organization,
        public={"client_id": CLIENT_VALUE},
        account_id="fake-acct-uno",
        connection_status="connected",
        configuration={"statement_label": "Kiosco", "max_items": 7, "amount_hint": "12.50"},
    )
    with registry_override(PublicFieldFake):
        context = resolve(task_ctx(organization), integration)
    assert context.account_id == "fake-acct-uno"
    assert context.credentials.names() == {"api_token", "webhook_secret", "client_id"}
    assert context.credentials.get("api_token") == secrets_of("Cuenta 1")["api_token"]
    assert context.credentials.get("client_id") == CLIENT_VALUE
    assert dict(context.configuration) == {
        "statement_label": "Kiosco",
        "max_items": 7,
        "amount_hint": Decimal("12.50"),
    }
    assert isinstance(context.configuration["amount_hint"], Decimal)


# --- AC-INT-16 / RN-INT-05 ---


def test_AC_INT_16_other_org_context_raises_and_decrypts_nothing(opened: list[uuid.UUID]) -> None:
    org_a, org_b = new_org("A"), new_org("B")
    integration = new_integration(org_a)
    with capture_logs() as logs, pytest.raises(NotFound):
        resolve(task_ctx(org_b), integration)
    assert opened == []
    assert [log["result"] for log in logs if log["event"] == CONTEXT_RESOLVED_EVENT] == [
        "not_found"
    ]


def test_RN_INT_05_copied_ciphertext_fails_aad(opened: list[uuid.UUID]) -> None:
    org_a, org_b = new_org("A"), new_org("B")
    source = new_integration(org_a, "Cuenta 1")
    same_org = new_integration(org_a, "Cuenta 2")
    other_org = new_integration(org_b, "Cuenta 3")
    row = CredentialSet.objects.unscoped(PLATFORM).get(integration_id=source.pk)
    copied = {"ciphertext": bytes(row.ciphertext), "key_id": row.key_id}
    for target in (same_org, other_org):
        CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=target.pk).update(**copied)
    for target, organization in ((same_org, org_a), (other_org, org_b)):
        with capture_logs() as logs, pytest.raises(CredentialDecryptError) as error:
            resolve(task_ctx(organization), target)
        assert error.value.__context__ is None
        assert no_secret_in(repr(error.value) + str(logs), "Cuenta 1")
        assert [log["result"] for log in logs if log["event"] == CONTEXT_RESOLVED_EVENT] == [
            "decrypt_failed"
        ]
    assert opened == [same_org.pk, other_org.pk]


def test_RN_INT_05_nothing_decrypted_reaches_logs_or_repr() -> None:
    organization = new_org("A")
    integration = new_integration(organization)
    with capture_logs() as logs:
        context = resolve(task_ctx(organization), integration)
    assert no_secret_in(repr(context) + str(context) + repr(context.credentials), "Cuenta 1")
    resolved = [log for log in logs if log["event"] == CONTEXT_RESOLVED_EVENT]
    assert len(resolved) == 1
    assert set(resolved[0]) == {
        "event",
        "log_level",
        "integration_id",
        "provider_code",
        "operation",
        "result",
        "duration_ms",
    }
    assert resolved[0]["result"] == "resolved"
    assert resolved[0]["operation"] == "test_connection"
    assert no_secret_in(str(logs), "Cuenta 1")


# --- AC-INT-17 / AC-INT-18 (RN-INT-15) ---


def test_AC_INT_17_system_task_resolves_for_suspended_org() -> None:
    organization = new_org("A", OrgStatus.SUSPENDED)
    integration = new_integration(organization)
    ctx = task_ctx(organization)
    assert ctx.organization_status is OrgStatus.SUSPENDED
    context = resolve(ctx, integration)
    assert context.credentials.get("api_token") == secrets_of("Cuenta 1")["api_token"]


def test_AC_INT_18_system_task_resolves_inactive_integration() -> None:
    organization = new_org("A")
    integration = new_integration(organization, status="inactive", deactivated_at=NOW)
    context = resolve(task_ctx(organization), integration)
    assert context.credentials.get("webhook_secret") == secrets_of("Cuenta 1")["webhook_secret"]


def test_RF_INT_08_disconnected_raises_integration_without_credentials(
    opened: list[uuid.UUID],
) -> None:
    organization = new_org("A")
    integration = new_integration(
        organization, status="disconnected", deactivated_at=NOW, disconnected_at=NOW
    )
    with capture_logs() as logs, pytest.raises(IntegrationWithoutCredentials):
        resolve(task_ctx(organization), integration)
    assert opened == []
    assert [log["result"] for log in logs if log["event"] == CONTEXT_RESOLVED_EVENT] == [
        "without_credentials"
    ]


# --- AC-INT-44 (RNF-INT-02, ADR-0003 §5) ---


def test_AC_INT_44_resolves_with_old_and_new_key(settings: SettingsWrapper) -> None:
    use_keyring(settings, "k1", k1=K1)
    org_a, org_b = new_org("A"), new_org("B")
    integrations = {org_a: new_integration(org_a, "a1"), org_b: new_integration(org_b, "b1")}
    use_keyring(settings, "k2", k1=K1, k2=K2)
    for organization, integration in integrations.items():
        context = resolve(task_ctx(organization), integration)
        assert context.credentials.get("api_token") == secrets_of(integration.name)["api_token"]

    assert reencrypt_credentials(OPERATOR).failed == 0
    use_keyring(settings, "k2", k2=K2)
    for organization, integration in integrations.items():
        row = CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)
        assert row.key_id == "k2"
        context = resolve(task_ctx(organization), integration)
        assert context.credentials.get("api_token") == secrets_of(integration.name)["api_token"]


def test_AC_INT_44_key_not_in_keyring_logs_cipher_key_missing(settings: SettingsWrapper) -> None:
    use_keyring(settings, "k1", k1=K1)
    organization = new_org("A")
    integration = new_integration(organization, connection_status="unverified")
    use_keyring(settings, "k2", k2=K2)
    with capture_logs() as logs, pytest.raises(CredentialKeyUnavailable):
        resolve(task_ctx(organization), integration)
    missing = [log for log in logs if log["event"] == CIPHER_KEY_MISSING_EVENT]
    assert missing == [
        {
            "event": CIPHER_KEY_MISSING_EVENT,
            "log_level": "error",
            "integration_id": str(integration.pk),
            "cipher_key_id": "k1",
        }
    ]
    stored = Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)
    assert stored.connection_status == "unverified"
    assert stored.connection_reason is None
