"""Regenerate the webhook route key of an integration (RN-INT-27, RF-INT-14, design.md §7).

``regenerate_webhook_key(ctx, integration_id)`` gives the integration a new key, made as at its
creation (``models/integration.py::new_webhook_route_key``: 256 random bits), and returns it: the
response body is the only place it goes. Who may call it (owner or admin,
``integration.regenerate_webhook_key``) is the route's ``ActionPermission``.

One transaction (design.md §3.3): ``ensure_writable`` (``organization_suspended``, RN-INT-15),
the integration locked, the new key written and ``integration.webhook_key_regenerated`` emitted.
The previous key stops naming the integration when it commits, and if the event fails nothing
changes. Any status is allowed: the key is not part of the lifecycle of spec §10 (design.md §6.1
refuses it only by role, organization and suspension).

The row is locked ``FOR UPDATE``, not ``FOR NO KEY UPDATE`` (``selectors/integrations.py``): the key
has a unique index, so PostgreSQL's ``UPDATE`` of it takes ``FOR UPDATE`` anyway. Taking it first,
inside ``bounded_lock_wait``, keeps the wait for a new charge's ``FOR KEY SHARE`` bounded.

Neither key reaches a log, an exception nor the event (``C-16``, Q-041, design.md §6.4).
"""

from __future__ import annotations

import uuid

from django.db import transaction

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, ensure_writable
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.errors import integration_not_found
from apps.integrations.models import Integration
from apps.integrations.models.integration import new_webhook_route_key
from apps.integrations.services.audit import audit_trigger, record_event

_KEY_FIELDS = ["webhook_route_key", "updated_at"]


@audit_trigger(IntegrationsAuditAction.INTEGRATION_WEBHOOK_KEY_REGENERATED)
def regenerate_webhook_key(ctx: TenantContext, integration_id: uuid.UUID) -> str:
    with transaction.atomic():
        ensure_writable(ctx)
        integration = _lock_for_key_change(ctx, integration_id)
        integration.webhook_route_key = new_webhook_route_key()
        integration.save(update_fields=_KEY_FIELDS)
        record_event(
            IntegrationsAuditAction.INTEGRATION_WEBHOOK_KEY_REGENERATED,
            ctx=ctx,
            metadata={"integration_id": str(integration.pk)},
        )
    return str(integration.webhook_route_key)


def _lock_for_key_change(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    with bounded_lock_wait():
        integrations = Integration.objects.for_tenant(ctx).select_for_update()
        integration = integrations.filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    return integration
