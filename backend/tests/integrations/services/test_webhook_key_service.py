"""``regenerate_webhook_key`` with the organization suspended, at the service (RN-INT-15/27).

The route refuses it before the service runs (``test_webhook_key_regenerate.py``, AC-INT-17), so
without this test taking ``ensure_writable`` out of the service survived ``tests/integrations`` and
``tests/cross_tenant`` (review of #276). The context is resolved while the organization is active
and the suspension comes after, as a request that read a stale status: the service must look again
inside its transaction. Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.selectors.webhook_routing import (
    RoutedIntegration,
    find_by_webhook_route_key,
)
from apps.integrations.services.webhook_key import regenerate_webhook_key
from tests.integrations.services.test_lifecycle_deactivate_reactivate import (
    admin_of,
    new_integration,
    scoped,
    stored,
)
from tests.tenancy.locking import new_org, set_status

pytestmark = pytest.mark.django_db


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


def test_AC_INT_17_regenerate_service_refuses_suspended_organization(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = new_integration(organization)
    previous = stored(integration).webhook_route_key
    ctx = admin_of(organization)  # resolved while active
    set_status(organization, OrgStatus.SUSPENDED)

    with pytest.raises(OrganizationSuspended):
        scoped(regenerate_webhook_key, ctx, integration.id)

    assert stored(integration).webhook_route_key == previous
    assert find_by_webhook_route_key(previous) == RoutedIntegration(organization.id, integration.id)
    assert recorded.events == []


def test_RN_INT_27_regenerate_service_works_while_active(recorded: RecordingSink) -> None:
    """The same setup without the suspension regenerates: the refusal above is the suspension's."""
    organization = new_org("A")
    integration = new_integration(organization)
    previous = stored(integration).webhook_route_key

    ctx = admin_of(organization)
    with tenant_scope(ctx):  # as a request runs it (SPEC-02 design.md §3.1)
        new = regenerate_webhook_key(ctx, integration.id)

    assert stored(integration).webhook_route_key == new != previous
    assert find_by_webhook_route_key(previous) is None
    assert len(recorded.events) == 1
