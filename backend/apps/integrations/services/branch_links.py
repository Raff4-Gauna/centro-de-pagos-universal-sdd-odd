"""Deactivate and reactivate a ``Branch`` ↔ integration link (RN-INT-14, 18, 23; Q-429, Q-431 b)).

``deactivate_link(ctx, link_id)`` and ``reactivate_link(ctx, link_id)``. Who may call them (owner
or admin, ``branch_link.deactivate``/``reactivate``) is the route's ``ActionPermission``, as in the
integration's lifecycle services. Creating a link calls the provider and arrives with its task.

Every write runs in one transaction (design.md §3.3, §4.6): ``ensure_writable``
(``organization_suspended`` if the organization is suspended, RN-INT-15), the link locked
``FOR UPDATE`` (``404 not_found`` for one of another organization, the body of one that does not
exist, RN-INT-09), the decision of ``domain/lifecycle.py::decide_link_event`` (spec §10), the write
and its event in the audit.

- Deactivating sets ``is_active=false`` and ``deactivated_at``. It touches nothing else: the Store
  reference, the data and the registers keep theirs; the registers stop being usable for new
  charges by RN-INT-26 (RN-INT-14, Q-424).
- Reactivating sets ``is_active=true`` and clears ``deactivated_at``: the same link, with its Store
  reference, never a new one (Q-429). It does not require the integration nor the ``Branch`` to be
  active: Q-431 b) restricts creation only (spec §10, design.md §4.6). What is reactivated over
  something inactive stays unusable (RN-INT-26, AC-INT-46).
- Neither calls the provider: the reference to the Store is only kept (design.md §4.6).
- Deactivating an inactive link or reactivating an active one is ``409 invalid_transition``;
  ``transition.rejected`` is emitted **after** the transaction, so its rollback does not take the
  event (design.md §3.3). Its metadata carries ``entity``/``entity_id`` as SPEC-02's and the
  ``branch_link_id`` every event of this module carries (design.md §6.4).

The row is locked ``FOR UPDATE``, as design.md §4.6 says (``select_for_update``), inside
``bounded_lock_wait`` after ``ensure_writable`` has locked the organization (lock order of §4.6).
"""

from __future__ import annotations

import uuid

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.lifecycle import ActivityEvent, Entity, decide_link_event
from apps.integrations.errors import InvalidTransition
from apps.integrations.models import BranchLink
from apps.integrations.selectors.branch_links import BRANCH_LINK_NOT_FOUND
from apps.integrations.services.audit import audit_trigger, record_event

_STATE_FIELDS = ["is_active", "deactivated_at", "updated_at"]


@audit_trigger(IntegrationsAuditAction.BRANCH_LINK_DEACTIVATED)
def deactivate_link(ctx: TenantContext, link_id: uuid.UUID) -> BranchLink:
    return _change(ctx, link_id, ActivityEvent.DEACTIVATE)


@audit_trigger(IntegrationsAuditAction.BRANCH_LINK_REACTIVATED)
def reactivate_link(ctx: TenantContext, link_id: uuid.UUID) -> BranchLink:
    """The same link back to active, with its Store reference, without the provider (Q-429)."""
    return _change(ctx, link_id, ActivityEvent.REACTIVATE)


_EVENTS = {
    ActivityEvent.DEACTIVATE: IntegrationsAuditAction.BRANCH_LINK_DEACTIVATED,
    ActivityEvent.REACTIVATE: IntegrationsAuditAction.BRANCH_LINK_REACTIVATED,
}


def _change(ctx: TenantContext, link_id: uuid.UUID, event: ActivityEvent) -> BranchLink:
    with transaction.atomic():
        ensure_writable(ctx)
        link = _lock_link(ctx, link_id)
        try:
            active = decide_link_event(link.is_active, event)
        except lifecycle.InvalidTransition as error:
            refused = error
        else:
            link.is_active = active
            link.deactivated_at = None if active else timezone.now()
            # Activity frees nor takes any unique value: no constraint of a valid row refuses it.
            link.save(update_fields=_STATE_FIELDS)
            record_event(_EVENTS[event], ctx=ctx, metadata=_metadata(link))
            return link
    raise _rejected(ctx, link, refused)


def _lock_link(ctx: TenantContext, link_id: uuid.UUID) -> BranchLink:
    with bounded_lock_wait():
        links = BranchLink.objects.for_tenant(ctx).select_for_update()
        link = links.filter(pk=link_id).first()
    if link is None:
        raise NotFound(BRANCH_LINK_NOT_FOUND)
    return link


def _metadata(link: BranchLink) -> dict[str, object]:
    return {"branch_link_id": str(link.pk)}


def _rejected(
    ctx: TenantContext, link: BranchLink, refused: lifecycle.InvalidTransition
) -> InvalidTransition:
    """Emits ``transition.rejected`` (outside the transaction) and gives the ``409`` to raise."""
    metadata = {
        "entity": Entity.BRANCH_LINK.value,
        "entity_id": str(link.pk),
        **_metadata(link),
        "status": refused.status,
        "event": refused.event,
    }
    record_event(IntegrationsAuditAction.TRANSITION_REJECTED, ctx=ctx, metadata=metadata)
    return InvalidTransition()
