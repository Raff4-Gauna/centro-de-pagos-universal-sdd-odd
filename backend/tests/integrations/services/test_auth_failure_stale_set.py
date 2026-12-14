"""An auth error of a credential set that is gone (``services/auth_failure.py``; RN-INT-21).

A disconnection deletes the set and a reactivation inserts another row, at version 1 again
(design.md §4.3). A ``provider_session`` opened with the old one may still get its
``ProviderAuthError`` afterwards: the provider refused the old set, so the new one is left as it is
(design.md §4.7). The changes run in their own thread and connection and commit while the session
is open, as another request does. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import (
    BaseAdapter,
    ErrorReason,
    Operation,
    ProviderAuthError,
    ProviderRef,
)
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.services.auth_failure import (
    PROVIDER_AUTH_FAILURE_EVENT,
    report_provider_auth_error,
)
from apps.integrations.services.integration_lifecycle import (
    disconnect_integration,
    reactivate_with_credentials,
)
from apps.integrations.services.provider_gateway import provider_session
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_new_charge_lock import InThread
from tests.integrations.services.test_replace_concurrency import (
    ACCOUNT_X,
    J2,
    NAME,
    PATIENCE,
    connected_x,
    fake_registered,
    no_cached_loggers,
    recorded,
    stored_set,
)
from tests.integrations.services.test_resolve_context import new_integration, task_ctx
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = [pytest.mark.integration, pytest.mark.django_db(transaction=True)]

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

Work = Callable[[TenantContext, uuid.UUID], object]
CHARGE_REF = ProviderRef("fake-chg-desconocido")


def connected_integration() -> Integration:
    return new_integration(new_org("A"), NAME, account_id=ACCOUNT_X, connection_status="connected")


def row_of(integration: Integration) -> dict[str, Any]:
    """Every column: status, reason, check date and ``updated_at`` among them."""
    return dict(Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).values().get())


def disconnect_and_reactivate(ctx: TenantContext, integration_id: uuid.UUID) -> None:
    disconnect_integration(ctx, integration_id)
    reactivate_with_credentials(ctx, integration_id, credentials=J2)


def committed(work: Work, integration: Integration) -> None:
    other_request = InThread(work, admin_of(integration.organization), integration.pk)
    other_request.start()
    other_request.join(PATIENCE)
    assert not other_request.is_alive()
    assert other_request.error is None


class Change:
    """``work`` committed while the session is open, and what it left before the call."""

    def __init__(self, work: Work, integration: Integration, recorded: RecordingSink) -> None:
        self.work, self.integration, self.recorded = work, integration, recorded

    def then_get_charge(self, adapter: BaseAdapter) -> None:
        committed(self.work, self.integration)
        self.row, self.events = row_of(self.integration), [*self.recorded.events]
        adapter.get_charge(CHARGE_REF)

    def assert_nothing_changed_since(self) -> None:
        assert row_of(self.integration) == self.row
        assert self.recorded.events == self.events


def test_RN_INT_21_auth_error_of_the_old_set_does_not_mark_the_reactivated_one(
    recorded: RecordingSink,
) -> None:
    integration = connected_integration()
    old = stored_set(integration)
    ctx = task_ctx(integration.organization)
    change = Change(disconnect_and_reactivate, integration, recorded)
    world.script(Operation.TEST_CONNECTION, connected_x())
    error = ProviderAuthError(provider_code="fake")
    world.script(Operation.GET_CHARGE, error)

    with (
        capture_logs() as logs,
        pytest.raises(ProviderAuthError) as raised,
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        change.then_get_charge(adapter)

    assert raised.value is error  # the operation still fails with the provider's error
    # Another row at the same version: only its id tells it from the old one.
    new = stored_set(integration)
    assert new.pk != old.pk
    assert (old.version, new.version) == (1, 1)
    assert change.row["connection_status"] == "connected"
    change.assert_nothing_changed_since()
    [failure] = [log for log in logs if log["event"] == PROVIDER_AUTH_FAILURE_EVENT]
    assert failure["applied"] is False


def test_RN_INT_21_auth_error_without_a_set_never_applies(recorded: RecordingSink) -> None:
    """Disconnected while the session was open; nor does a report without a set to name."""
    integration = connected_integration()
    ctx = task_ctx(integration.organization)
    change = Change(disconnect_integration, integration, recorded)
    world.script(Operation.GET_CHARGE, ProviderAuthError(provider_code="fake"))

    with (
        pytest.raises(ProviderAuthError),
        tenant_scope(ctx),
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE) as adapter,
    ):
        change.then_get_charge(adapter)
    assert not CredentialSet.objects.unscoped(PLATFORM).filter(integration=integration).exists()
    change.assert_nothing_changed_since()

    with tenant_scope(ctx):
        applied = report_provider_auth_error(
            ctx,
            integration.pk,
            credential_set_id=None,
            version=None,
            reason=ErrorReason.PROVIDER_AUTH_ERROR,
            operation=Operation.GET_CHARGE,
        )
    assert applied is False
    change.assert_nothing_changed_since()
