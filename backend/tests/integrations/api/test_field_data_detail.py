"""The detail shows stored data in the current schema version (RN-INT-28, design.md §12.3, §12.9).

``GET /api/integrations/`` and ``GET /api/integrations/{id}/`` as an ``owner``, with the adapters of
``tests/fakes/field_migrations.py`` in version 3: ``management.configuration`` and
``management.credentials.public_fields`` come in the version 3 shape and the row stays as it was
(AC-INT-47). When a section can't be carried, the answer is still ``200`` with only the fields the
current schema declares non-secret, and one ``ERROR`` log ``operation=read_detail`` (AC-INT-49).
Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common import feature_flags
from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.selectors.catalog import provider_flag
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import (
    CONFIGURATION_V3,
    CREDENTIALS_V3,
    MIGRATED_ADAPTER,
    RAISING_ADAPTER,
)
from tests.integrations.api.test_webhook_key_regenerate import member
from tests.integrations.services.test_field_data_writes import row, set_of, stored_in_v1
from tests.tenancy.api.probe import as_member
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

INTEGRATIONS = "/api/integrations/"
OUTDATED = "integrations.field_data_outdated"


@pytest.fixture(autouse=True)
def migrated_registered(
    settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    adapters = (MIGRATED_ADAPTER, RAISING_ADAPTER)
    flags = {provider_flag(adapter.provider_code): True for adapter in adapters}
    for flag in flags:
        monkeypatch.setitem(feature_flags.REGISTRY, flag, "test only")
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, **flags}
    with registry_override(*adapters):
        yield


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers (see T-INT-13)."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


def details(client: Client, organization: Organization, integration: Integration) -> list[Any]:
    """The ``management`` of the integration in the detail and in the listing."""
    headers = as_member(member(organization, Role.OWNER), organization.id)
    one = client.get(f"{INTEGRATIONS}{integration.pk}/", headers=headers)
    listing = client.get(INTEGRATIONS, headers=headers)
    assert (one.status_code, listing.status_code) == (200, 200)
    return [one.json()["management"], listing.json()["results"][0]["management"]]


def stored(integration: Integration) -> tuple[Any, ...]:
    credential_set = set_of(integration)
    return (
        row(integration).configuration,
        row(integration).field_schema_version,
        credential_set.public_fields,
        credential_set.field_schema_version,
    )


def test_AC_INT_47_detail_shows_current_shape_without_writing(client: Client) -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization)
    before = stored(integration)
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()

    for management in details(client, organization, integration):
        assert management["configuration"] == dict(CONFIGURATION_V3)
        assert management["credentials"]["public_fields"] == dict(CREDENTIALS_V3)

    assert stored(integration) == before
    assert sink.events == []


def test_AC_INT_49_detail_falls_back_to_declared_fields(client: Client) -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization)
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        provider_code=RAISING_ADAPTER.provider_code
    )
    before = stored(integration)

    with capture_logs() as logs:
        managements = details(client, organization, integration)

    for management in managements:
        # ``statement_label`` and ``account_name`` are no longer declared in version 3.
        assert management["configuration"] == {"max_items": 10, "amount_hint": "12.50"}
        assert management["credentials"]["public_fields"] == {}
    assert stored(integration) == before
    outdated = [entry for entry in logs if entry["event"] == OUTDATED]
    assert {(entry["log_level"], entry["operation"], entry["section"]) for entry in outdated} == {
        ("error", "read_detail", "configuration"),
        ("error", "read_detail", "credentials"),
    }
    assert len(outdated) == 4  # two sections, in the detail and in the listing


def test_AC_INT_49_detail_checks_required_secrets_by_name(client: Client) -> None:
    """A set without a secret the schema requires is outdated: only the log tells it apart."""
    organization = new_org("A")
    integration = stored_in_v1(organization)
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).update(
        public_fields=dict(CREDENTIALS_V3), field_schema_version=3, secret_field_names=["x_hook"]
    )

    with capture_logs() as logs:
        managements = details(client, organization, integration)

    for management in managements:
        assert management["credentials"]["public_fields"] == dict(CREDENTIALS_V3)
    outdated = [entry for entry in logs if entry["event"] == OUTDATED]
    assert {(entry["section"], entry["kind"]) for entry in outdated} == {
        ("credentials", "invalid_result")
    }


def test_AC_INT_49_detail_hides_a_public_field_that_became_secret(client: Client) -> None:
    """A stored public field the current schema declares secret: ``200`` without its value."""
    organization = new_org("A")
    integration = stored_in_v1(organization)
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).update(
        public_fields={"api_token": "fake-now-secret-9c1d", "account_name": "fake-acct"}
    )
    before = stored(integration)

    with capture_logs() as logs:
        managements = details(client, organization, integration)

    for management in managements:
        credentials = management["credentials"]
        # Only what version 3 declares non-secret; ``api_token`` is secret, ``account_name`` gone.
        assert credentials["public_fields"] == {}
        assert "fake-now-secret-9c1d" not in str(management)
        assert management["configuration"] == dict(CONFIGURATION_V3)
    assert stored(integration) == before
    outdated = [entry for entry in logs if entry["event"] == OUTDATED]
    assert {(e["operation"], e["section"], e["kind"]) for e in outdated} == {
        ("read_detail", "credentials", "invalid_result")
    }
    assert "fake-now-secret-9c1d" not in str(logs)
