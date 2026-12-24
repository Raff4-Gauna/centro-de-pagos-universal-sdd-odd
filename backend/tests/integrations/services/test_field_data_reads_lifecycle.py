"""Replacing or reactivating tests the new set with the migrated configuration (RN-INT-28).

On the real database, with the adapters of ``tests/fakes/field_migrations.py`` in version 3: the
candidate context of a new set carries the configuration in version 3 shape (AC-INT-47), and a
configuration that can't be carried fails closed before the connection test, with no write and no
event (AC-INT-49). The fixtures and helpers come from ``test_field_data_reads.py``. Values are
synthetic.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import (
    ConnectionResult,
    ConnectionStatus,
    IntegrationContext,
    Operation,
)
from apps.integrations.errors import FieldDataOutdatedConflict
from apps.integrations.models import Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.services import integration_lifecycle, replace_credentials, writes
from apps.tenancy.models import Organization
from tests.fakes.field_migrations import CONFIGURATION_V3
from tests.integrations.services import test_field_data_reads as reads
from tests.integrations.services.test_field_data_writes import (
    NEW_SET,
    connected,
    row,
    set_of,
    stored_in_v1,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.tenancy.locking import new_org

pytestmark = pytest.mark.django_db

# The fixtures of the reads module: the adapters in version 3, uncached loggers, the audit sink.
migrated_registered = reads.migrated_registered
no_cached_loggers = reads.no_cached_loggers
events = reads.events


def spy_configurations(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The configuration of each candidate context that replace and reactivate test."""
    seen: list[dict[str, Any]] = []
    real = writes.run_connection_test

    def spy(adapter_cls: Any, candidate: IntegrationContext, **kwargs: Any) -> Any:
        seen.append(dict(candidate.configuration))
        return real(adapter_cls, candidate, **kwargs)

    monkeypatch.setattr(writes, "run_connection_test", spy)
    return seen


def disconnected_in_v1(organization: Organization, model: Integration) -> Integration:
    return stored_in_v1(
        organization,
        name="Cuenta 2",
        account_id="fake-acct-desconectada",
        connection_status="unverified",
        status="disconnected",
        deactivated_at=model.created_at,
        disconnected_at=model.created_at,
    )


def replace_and_reactivate(
    organization: Organization, replaced: Integration, other: Integration
) -> list[Callable[[], Any]]:
    ctx = admin_of(organization)

    def replace() -> Any:
        connected()
        with tenant_scope(ctx):
            return replace_credentials.replace_credentials(
                ctx, replaced.pk, credentials=dict(NEW_SET)
            )

    def reactivate() -> Any:
        status = ConnectionStatus(ConnectionResult.CONNECTED, account_id="fake-acct-desconectada")
        world.script(Operation.TEST_CONNECTION, status)
        with tenant_scope(ctx):
            return integration_lifecycle.reactivate_with_credentials(
                ctx, other.pk, credentials=dict(NEW_SET)
            )

    return [replace, reactivate]


@pytest.mark.parametrize("outdated", [False, True], ids=["migrated", "outdated"])
def test_AC_INT_49_replace_and_reactivate_test_migrated_configuration_or_fail_closed(
    outdated: bool, monkeypatch: pytest.MonkeyPatch, events: RecordingSink
) -> None:
    """AC-INT-47 for the candidate of a new set; AC-INT-49 when the configuration is outdated."""
    organization = new_org("A")
    replaced = stored_in_v1(organization)
    other = disconnected_in_v1(organization, replaced)
    for integration in (replaced, other):
        reads.change(integration, field_schema_version=4 if outdated else 1)
    before = [row(integration).configuration for integration in (replaced, other)]
    seen = spy_configurations(monkeypatch)

    for call in replace_and_reactivate(organization, replaced, other):
        if not outdated:
            call()
            continue
        with (
            capture_logs() as logs,
            pytest.raises(FieldDataOutdatedConflict),
        ):  # 409 by the API (Q-457 a))
            call()
        kinds = [entry["kind"] for entry in logs if entry["event"] == reads.OUTDATED]
        assert kinds == ["newer_than_adapter"]

    expected = {**CONFIGURATION_V3, "amount_hint": Decimal("12.50")}
    assert seen == ([] if outdated else [expected, expected])
    assert [row(integration).configuration for integration in (replaced, other)] == before
    assert [row(integration).field_schema_version for integration in (replaced, other)] == (
        [4, 4] if outdated else [1, 1]
    )
    if outdated:
        assert (set_of(replaced).version, row(other).status) == (1, "disconnected")
        assert events.events == []
