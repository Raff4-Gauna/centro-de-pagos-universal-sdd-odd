"""The integrations of the active organization (RF-INT-03, RN-INT-09, RN-INT-13, design.md §3.3).

Every read goes through ``Integration.objects.for_tenant(ctx)``: an integration of another
organization is never found nor listed.

- ``get_integration(ctx, integration_id)``: one integration in any state, or ``404 not_found`` with
  the same body for one of another organization and one that does not exist (RN-INT-09). It is also
  how the services of links and registers check that an integration they use belongs to the
  organization (RN-INT-13).
- ``lock_integration(ctx, integration_id)``: the same row ``FOR NO KEY UPDATE`` (its key never
  changes, and the composite foreign keys of the credential set and the link point at it), for the
  lifecycle services: two changes of one integration run one after the other. It waits at most the
  platform's lock timeout (``bounded_lock_wait``), inside the caller's transaction, after
  ``ensure_writable`` has locked the organization (lock order of design.md §4.6).
"""

from __future__ import annotations

import uuid

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, require_transaction
from apps.integrations.errors import integration_not_found
from apps.integrations.models import Integration


def get_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    integration = Integration.objects.for_tenant(ctx).filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    return integration


def lock_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    require_transaction("lock_integration")
    with bounded_lock_wait():
        integrations = Integration.objects.for_tenant(ctx).select_for_update(no_key=True)
        integration = integrations.filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    return integration
