"""Each write stores the current schema version of its section (RN-INT-28, §12.3; T-INT-56).

On the real database, with the adapter of ``tests/fakes/field_migrations.py`` in version 3: creating
an integration stores ``configuration`` and the set in version 3; editing the configuration stores
it with version 3; replacing the set and reactivating with a new one store the set in version 3
(AC-INT-48). A ``PATCH`` with only the name touches neither data nor versions. Comparing against the
migrated view, reading migrated and the command are T-INT-57/58/59. Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common import feature_flags
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import ConnectionResult, ConnectionStatus, Operation
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services import integration_lifecycle, replace_credentials
from apps.integrations.services.create_integration import create_integration
from apps.integrations.services.update_integration import update_integration
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import CONFIGURATION_V1, CREDENTIALS_V1, MIGRATED_ADAPTER
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

CODE = MIGRATED_ADAPTER.provider_code
CURRENT = MIGRATED_ADAPTER.field_schema.version
ACCOUNT = "fake-acct-versiones"
NEW_SET = {"api_token": "fake-juego-nuevo", "account_label": "fake-cuenta-nueva"}
CONFIGURATION = {"statement_text": "Kiosco", "amount_hint": "12.50", "has_statement": True}


@pytest.fixture(autouse=True)
def migrated_registered(
    settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """The adapter in version 3, registered and enabled, and an empty provider world."""
    monkeypatch.setitem(feature_flags.REGISTRY, provider_flag(CODE), "test only")
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag(CODE): True}
    world.reset()
    with registry_override(MIGRATED_ADAPTER):
        yield
    world.reset()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """The services log: a logger cached here would escape ``capture_logs`` in later tests."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


def stored_in_v1(organization: Organization, **fields: Any) -> Integration:
    """An integration of the adapter whose sections were written in version 1."""
    fields = {"account_id": ACCOUNT, "connection_status": "connected", **fields}
    integration = new_integration(organization, public=dict(CREDENTIALS_V1), **fields)
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        provider_code=CODE, configuration=dict(CONFIGURATION_V1)
    )
    return row(integration)


def row(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def set_of(integration: Integration) -> CredentialSet:
    return CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)


def connected() -> None:
    status = ConnectionStatus(ConnectionResult.CONNECTED, account_id=ACCOUNT)
    world.script(Operation.TEST_CONNECTION, status)


def test_AC_INT_48_create_stores_current_version_in_both_sections() -> None:
    ctx = admin_of(new_org("A"))
    body = {
        "provider_code": CODE,
        "name": "Cuenta 1",
        "environment": "test",
        "credentials": {"api_token": "fake-cuenta-uno", "account_label": "fake-cuenta"},
        "configuration": CONFIGURATION,
    }
    with tenant_scope(ctx):
        created = create_integration(ctx, **body)

    stored = row(created.integration)
    assert (stored.configuration, stored.field_schema_version) == (CONFIGURATION, CURRENT)
    credential_set = set_of(stored)
    assert credential_set.public_fields == {"account_label": "fake-cuenta"}
    assert credential_set.field_schema_version == CURRENT


def test_AC_INT_48_patch_configuration_stores_current_version() -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization)
    ctx = admin_of(organization)

    with tenant_scope(ctx):
        update_integration(ctx, integration.pk, {"configuration": CONFIGURATION})

    stored = row(integration)
    assert (stored.configuration, stored.field_schema_version) == (CONFIGURATION, CURRENT)
    # The configuration does not touch the set: its data and version stay as they were.
    credential_set = set_of(integration)
    assert credential_set.public_fields == dict(CREDENTIALS_V1)
    assert credential_set.field_schema_version == 1


def test_AC_INT_48_replace_and_reactivate_store_current_version() -> None:
    organization = new_org("A")
    replaced = stored_in_v1(organization)
    disconnected = stored_in_v1(
        organization,
        name="Cuenta 2",
        account_id="fake-acct-otra",
        connection_status="unverified",
        status="disconnected",
        deactivated_at=replaced.created_at,
        disconnected_at=replaced.created_at,
    )
    ctx = admin_of(organization)

    connected()
    with tenant_scope(ctx):
        replace_credentials.replace_credentials(ctx, replaced.pk, credentials=dict(NEW_SET))
    world.script(
        Operation.TEST_CONNECTION,
        ConnectionStatus(ConnectionResult.CONNECTED, account_id="fake-acct-otra"),
    )
    with tenant_scope(ctx):
        integration_lifecycle.reactivate_with_credentials(
            ctx, disconnected.pk, credentials=dict(NEW_SET)
        )

    for integration in (replaced, disconnected):
        credential_set = set_of(integration)
        assert credential_set.public_fields == {"account_label": "fake-cuenta-nueva"}
        assert credential_set.field_schema_version == CURRENT
        # Only the set is a new section: the configuration keeps its data and version.
        stored = row(integration)
        assert (stored.configuration, stored.field_schema_version) == (dict(CONFIGURATION_V1), 1)


def test_AC_INT_48_name_only_patch_keeps_data_and_versions() -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization)
    ctx = admin_of(organization)

    with tenant_scope(ctx):
        update_integration(ctx, integration.pk, {"name": "Otro nombre"})

    stored = row(integration)
    assert stored.name == "Otro nombre"
    assert (stored.configuration, stored.field_schema_version) == (dict(CONFIGURATION_V1), 1)
    credential_set = set_of(integration)
    assert (credential_set.public_fields, credential_set.field_schema_version) == (
        dict(CREDENTIALS_V1),
        1,
    )
