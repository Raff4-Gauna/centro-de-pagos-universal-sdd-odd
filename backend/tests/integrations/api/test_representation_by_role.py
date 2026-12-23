"""What each role reads of an integration (RN-INT-04, RN-INT-20, RN-INT-27, RF-INT-03; T-INT-22).

AC-INT-06: ``owner`` and ``admin`` get the detail (``management``): of a secret field only that it
is configured and the date of the last update, never the value nor any part of it; the non-secret
fields and the account id in full. AC-INT-30: ``operator`` and ``viewer`` get the summary without
``management``: no credential nor configuration field, no account id, no "configured" mark.
AC-INT-41: the webhook route key is in the detail and never in the summary.

The summary also carries ``capabilities``, ``provider_display_name`` and ``provider_available``
from the engine's registry (design.md §6.5, Q-422 a)): a provider out of the registry, or with
its flag off, stays visible and is not available. Values are synthetic (``fake-…``).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.db import transaction
from django.test import Client
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.api.schema import spectacular_settings
from apps.common.authz.roles import Role
from apps.common.tenancy.current import tenant_scope
from apps.identity.models import User
from apps.integrations.domain.connection import IntegrationConnectionStatus
from apps.integrations.domain.credential_cipher import seal
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.engine import FieldSchema, FieldSpec, FieldType
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.test_integration_constraints import insert
from tests.tenancy.api.probe import add_member, as_member, new_org, new_user
from tests.tenancy.locking import system_ctx

pytestmark = pytest.mark.django_db

INTEGRATIONS = "/api/integrations/"
FAKE_FLAG = "INTEGRATIONS_PROVIDER_FAKE"
HIDDEN_VALUE = "fake-tango-mango-tango"
HIDDEN_HOOK_VALUE = "fake-delta-bravo-delta"
PUBLIC_VALUE = "fake-public-value-of-the-account"
ACCOUNT = "fake-account-0042"
CONFIGURATION: dict[str, Any] = {"statement_label": "fake-label-0042", "max_items": 7}
# The fake declaring the public field these sets store: the detail shows only declared fields
# (RN-INT-28, design.md §12.3).
PublicKeyFake = fake_adapter_class(
    field_schema=FieldSchema(
        credentials=(
            *FakeAdapter.field_schema.credentials,
            FieldSpec("public_key", FieldType.STRING, "Clave pública", required=False),
        ),
        configuration=FakeAdapter.field_schema.configuration,
        branch_link=FakeAdapter.field_schema.branch_link,
    )
)
SUMMARY_KEYS = {
    "id",
    "name",
    "provider_code",
    "provider_display_name",
    "environment",
    "status",
    "connection_status",
    "capabilities",
    "provider_available",
    "allowed_actions",
}
MANAGEMENT_KEYS = {
    "connection_reason",
    "connection_checked_at",
    "account_id",
    "account_unconfirmed",
    "configuration",
    "credentials",
    "webhook_route_key",
    "disconnect_blocked_reason",
    "created_at",
    "created_by_id",
    "deactivated_at",
    "disconnected_at",
}
FAKE_CAPABILITIES = sorted(capability.value for capability in FakeAdapter.capabilities)
ON_ACTIVE = [
    "integration.update",
    "integration.replace_credentials",
    "integration.test_connection",
    "integration.deactivate",
    "integration.disconnect",
    "integration.regenerate_webhook_key",
]


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers (see T-INT-13)."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def fake_on(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, FAKE_FLAG: True}
    with registry_override(PublicKeyFake):
        yield


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def member(organization: Organization, role: Role) -> User:
    user = new_user(f"{role.value}-{uuid.uuid4().hex[:8]}")
    add_member(organization, user, role)
    return user


def with_credentials(organization: Organization) -> tuple[Integration, bytes]:
    """A connected integration with a real sealed set: one public field, two secret ones."""
    integration = insert(
        organization,
        connection_status=IntegrationConnectionStatus.CONNECTED.value,
        connection_checked_at=timezone.now(),
        account_id=ACCOUNT,
        configuration=CONFIGURATION,
    )
    secrets = {"api_token": HIDDEN_VALUE, "webhook_secret": HIDDEN_HOOK_VALUE}
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        sealed = seal(get_keyring(), organization.id, integration.id, secrets)
        CredentialSet.objects.for_tenant(ctx).create(
            integration=integration,
            version=1,
            key_id=sealed.key_id,
            format_version=sealed.format_version,
            ciphertext=sealed.blob,
            public_fields={"public_key": PUBLIC_VALUE},
            secret_field_names=sorted(secrets),
            credentials_updated_at=timezone.now(),
            updated_by=member(organization, Role.ADMIN),
        )
    return integration, sealed.blob


def read(client: Client, user: User, organization: Organization, path: str) -> Any:
    return client.get(path, headers=as_member(user, organization.id))


def both(client: Client, user: User, org: Organization, integration: Integration) -> list[Any]:
    """The integration as the listing and as the detail show it."""
    listed = read(client, user, org, INTEGRATIONS)
    seen = read(client, user, org, f"{INTEGRATIONS}{integration.pk}/")
    assert (listed.status_code, seen.status_code) == (200, 200)
    [row] = [row for row in listed.json()["results"] if row["id"] == str(integration.pk)]
    return [(row, listed.content.decode()), (seen.json(), seen.content.decode())]


def parts_of(value: str, size: int = 6) -> set[str]:
    """Every piece of ``value`` of ``size`` characters: a prefix or a suffix is one of them."""
    return {value[start : start + size] for start in range(len(value) - size + 1)}


# --- AC-INT-06: owner and admin ---


@pytest.mark.usefixtures("fake_on")
@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_06_owner_sees_configured_and_date_never_secret(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration, ciphertext = with_credentials(org_a)

    for body, text in both(client, member(org_a, role), org_a, integration):
        credentials = body["management"]["credentials"]
        assert credentials["secret_fields"] == [
            {"name": "api_token", "configured": True},
            {"name": "webhook_secret", "configured": True},
        ]
        assert credentials["updated_at"] is not None
        for value in (HIDDEN_VALUE, HIDDEN_HOOK_VALUE):
            # Neither whole nor any piece of it: no prefix, no suffix, no mask around a part.
            assert not [piece for piece in parts_of(value) if piece in text], role
        assert ciphertext.hex() not in text
        assert "ciphertext" not in text
        assert "key_id" not in text


@pytest.mark.usefixtures("fake_on")
@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_06_public_fields_and_account_full(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration, _ = with_credentials(org_a)

    for body, _ in both(client, member(org_a, role), org_a, integration):
        management = body["management"]
        assert set(body) == SUMMARY_KEYS | {"management"}
        assert set(management) == MANAGEMENT_KEYS
        assert management["credentials"]["public_fields"] == {"public_key": PUBLIC_VALUE}
        assert management["account_id"] == ACCOUNT
        assert management["configuration"] == CONFIGURATION
        assert management["account_unconfirmed"] is False
        assert management["created_by_id"] == str(integration.created_by_id)


def test_RF_INT_03_without_credentials_the_detail_says_null(
    client: Client, org_a: Organization
) -> None:
    """A disconnected integration has no set (RN-INT-24): ``credentials`` is ``null``."""
    integration = insert(
        org_a,
        status=IntegrationStatus.DISCONNECTED.value,
        deactivated_at=timezone.now(),
        disconnected_at=timezone.now(),
    )

    for body, _ in both(client, member(org_a, Role.OWNER), org_a, integration):
        assert body["management"]["credentials"] is None
        assert body["management"]["disconnected_at"] is not None
        assert body["allowed_actions"] == [
            "integration.update",
            "integration.reactivate",
            "integration.regenerate_webhook_key",
        ]


# --- AC-INT-30: operator and viewer ---


@pytest.mark.usefixtures("fake_on")
@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_30_operator_viewer_get_summary_without_management(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration, _ = with_credentials(org_a)

    for body, text in both(client, member(org_a, role), org_a, integration):
        assert set(body) == SUMMARY_KEYS
        assert body["name"] == integration.name
        assert (body["provider_code"], body["environment"]) == ("fake", "test")
        assert (body["status"], body["connection_status"]) == ("active", "connected")
        assert body["capabilities"] == FAKE_CAPABILITIES
        assert body["allowed_actions"] == []
        for value in (
            HIDDEN_VALUE,
            HIDDEN_HOOK_VALUE,
            PUBLIC_VALUE,
            ACCOUNT,
            CONFIGURATION["statement_label"],
            integration.webhook_route_key,
        ):
            assert value not in text, role
        for key in ("configured", "credentials", "configuration", "account_id", "public_key"):
            assert key not in text, role


# --- AC-INT-41: the webhook route key ---


def test_AC_INT_41_detail_has_key_summary_does_not(client: Client, org_a: Organization) -> None:
    first, second = insert(org_a, "Cuenta 1"), insert(org_a, "Cuenta 2")
    assert first.webhook_route_key != second.webhook_route_key

    for role in (Role.OWNER, Role.ADMIN):
        for body, _ in both(client, member(org_a, role), org_a, first):
            assert body["management"]["webhook_route_key"] == first.webhook_route_key
    for role in (Role.OPERATOR, Role.VIEWER):
        for _, text in both(client, member(org_a, role), org_a, first):
            assert first.webhook_route_key not in text
            assert second.webhook_route_key not in text


# --- Q-422 a): the provider as the registry knows it ---


def test_RF_INT_03_unregistered_provider_stays_visible_and_unavailable(
    client: Client, org_a: Organization
) -> None:
    """``config.settings.test`` registers no adapter: ``fake`` is out of the registry."""
    integration = insert(org_a)

    for body, _ in both(client, member(org_a, Role.VIEWER), org_a, integration):
        assert body["provider_available"] is False
        assert body["capabilities"] == []
        assert body["provider_display_name"] == "fake"


def test_RF_INT_03_flag_off_keeps_capabilities_but_not_available(
    client: Client, org_a: Organization, settings: SettingsWrapper
) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, FAKE_FLAG: False}
    integration = insert(org_a)

    with registry_override(FakeAdapter):
        for body, _ in both(client, member(org_a, Role.VIEWER), org_a, integration):
            assert body["provider_available"] is False
            assert body["capabilities"] == FAKE_CAPABILITIES
            assert body["provider_display_name"] == FakeAdapter.display_name


@pytest.mark.usefixtures("fake_on")
def test_RF_INT_03_registered_and_enabled_is_available(client: Client, org_a: Organization) -> None:
    integration = insert(org_a)

    for body, _ in both(client, member(org_a, Role.OWNER), org_a, integration):
        assert body["provider_available"] is True
        assert body["provider_display_name"] == FakeAdapter.display_name
        assert body["allowed_actions"] == ON_ACTIVE


def test_RF_INT_03_inactive_offers_reactivate_not_deactivate(
    client: Client, org_a: Organization
) -> None:
    integration = insert(
        org_a, status=IntegrationStatus.INACTIVE.value, deactivated_at=timezone.now()
    )

    for body, _ in both(client, member(org_a, Role.ADMIN), org_a, integration):
        assert body["allowed_actions"] == [
            "integration.update",
            "integration.replace_credentials",
            "integration.test_connection",
            "integration.reactivate",
            "integration.disconnect",
            "integration.regenerate_webhook_key",
        ]


def test_RF_INT_03_contract_enums_match_the_domain() -> None:
    overrides = spectacular_settings()["ENUM_NAME_OVERRIDES"]

    assert overrides["IntegrationStatusEnum"] == [status.value for status in IntegrationStatus]
    assert overrides["IntegrationConnectionStatusEnum"] == [
        status.value for status in IntegrationConnectionStatus
    ]
