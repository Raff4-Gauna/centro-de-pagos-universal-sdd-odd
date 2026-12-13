"""The lock a new charge takes on its integration (RN-INT-24, RN-INT-26, design.md §4.5).

``lock_integration_for_new_charge(ctx, integration_id)``: SPEC-06 calls it inside the transaction
that inserts the ``pending`` charge, before the insert and after ``ensure_writable`` (lock order:
organization, then integration). It gives a ``NewChargeLock`` or raises
``IntegrationNotUsable(reason)``; an integration of another organization is the ``404 not_found``
of one that does not exist (RN-INT-09).

1. ``SELECT ... FOR KEY SHARE`` of the row, by organization and id. It conflicts with the ``FOR
   UPDATE`` of a disconnection: either the charge commits its ``pending`` first and the
   disconnection sees it, or the charge waits and finds the integration disconnected. It does not
   conflict with itself nor with the ``NO KEY UPDATE`` of a status change or a replacement of
   credentials: charges never wait for each other. Django's ``select_for_update`` has no ``KEY
   SHARE`` on PostgreSQL (only ``NO KEY``), hence the raw SQL; it reads no data. The wait is
   bounded (``bounded_lock_wait``: ``503 organization_busy``).
2. A second statement, so it sees what committed while the first one waited, reads the integration
   **and** the version of its credential set. One statement, because a replacement may commit in
   between (the lock does not stop it): a version that goes with another set's
   ``account_unconfirmed`` would let a charge through with an unconfirmed account (Q-430 a)).
3. "Usable" again, with the conditions of ``get_usable_integration``. The method of the charge is
   not an argument here (design.md §3.7): any charge capability passes. The exact one was asked to
   ``get_usable_integration`` and cannot change in between: adapters declare it in their class.

``NewChargeLock.credential_version`` is the set the charge was admitted with. SPEC-06 hands the
whole value to ``provider_session``, which refuses to call the provider if the set is another one
by then (T-INT-36). It holds no lock by itself: the row is free once the transaction ends.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import connection
from django.db.models import OuterRef, Subquery

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, require_transaction
from apps.integrations.engine import PAYMENT_CAPABILITIES
from apps.integrations.errors import integration_not_found
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.selectors.usability import (
    IntegrationNotUsable,
    IntegrationNotUsableReason,
    integration_not_usable_reason,
)

_LOCK_SQL = (
    "SELECT id FROM integrations_integration WHERE organization_id = %s AND id = %s FOR KEY SHARE"
)
_VERSION = "credential_version"


@dataclass(frozen=True, slots=True)
class NewChargeLock:
    """The integration a new charge was admitted on, and the version of its set at that moment."""

    integration_id: uuid.UUID
    credential_version: int


def lock_integration_for_new_charge(ctx: TenantContext, integration_id: uuid.UUID) -> NewChargeLock:
    require_transaction("lock_integration_for_new_charge")
    # Built before the lock (it runs after it): ``for_tenant`` refuses a ``ctx`` that is not the
    # active organization's, and then nothing is locked.
    version = CredentialSet.objects.for_tenant(ctx).filter(integration_id=OuterRef("pk"))
    integrations = Integration.objects.for_tenant(ctx).annotate(
        **{_VERSION: Subquery(version.values("version")[:1])}
    )
    with bounded_lock_wait(), connection.cursor() as cursor:
        cursor.execute(_LOCK_SQL, (ctx.organization_id, integration_id))
    integration = integrations.filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    reason = integration_not_usable_reason(integration, PAYMENT_CAPABILITIES)
    credential_version: int | None = getattr(integration, _VERSION)
    if reason is not None:
        raise IntegrationNotUsable(reason)
    if credential_version is None:
        # Only a disconnected integration has no set (RN-INT-24): without one there is no charge.
        raise IntegrationNotUsable(IntegrationNotUsableReason.INACTIVE)
    return NewChargeLock(integration_id=integration.pk, credential_version=credential_version)
