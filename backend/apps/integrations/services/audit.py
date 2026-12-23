"""How SPEC-04's services emit audit (RF-INT-12, RN-INT-17, design.md §3.3, §6.4).

The pattern of SPEC-02 (``apps.tenancy.services.audit``): ``record_event`` builds the event from
the tenant context (actor and organization) and the clock, then emits it through the audit port.
Call it inside the service's ``transaction.atomic()``, except for the audited rejections
(``transition.rejected``), which go after it (design.md §3.3).

Every event but the operator's (``ORGANIZATION_EVENTS``: ``integration.credentials_reencrypted``
and ``integration.field_data_migrated``) names the affected integration, register or link in
``metadata`` (``ENTITY_KEYS``, design.md §6.4); one that does not is refused with
``ValueError`` before anything is emitted. ``metadata`` carries names and ids, never a credential
value, ciphertext, key nor the webhook route key (RNF-INT-01).

``AUDIT_TRIGGERS`` maps each action to the service function that emits it. Each service registers
itself with ``@audit_trigger(...)`` when it arrives; T-INT-42 drives every entry and fails on an
action without one. One function per action: the one the completeness test calls.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TypeVar

from django.utils import timezone

from apps.common.audit.port import AuditActor, AuditEvent, emit
from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.audit_events import (
    ENTITY_KEYS,
    ORGANIZATION_EVENTS,
    IntegrationsAuditAction,
)

Trigger = Callable[..., object]
F = TypeVar("F", bound=Trigger)

AUDIT_TRIGGERS: dict[IntegrationsAuditAction, Trigger] = {}


def audit_trigger(
    *actions: IntegrationsAuditAction,
    registry: dict[IntegrationsAuditAction, Trigger] = AUDIT_TRIGGERS,
) -> Callable[[F], F]:
    def register(function: F) -> F:
        for action in actions:
            current = registry.setdefault(action, function)
            if current is not function:
                raise ValueError(f"{action} already has a trigger: {current.__qualname__}")
        return function

    return register


def record_event(
    action: IntegrationsAuditAction,
    *,
    ctx: TenantContext,
    actor: AuditActor | None = None,
    reason: str | None = None,
    metadata: Mapping[str, object] | None = None,
) -> AuditEvent:
    """``actor`` replaces the context's (the operator of a command); the event is returned."""
    audited = IntegrationsAuditAction(action)
    data = dict(metadata or {})
    if audited not in ORGANIZATION_EVENTS and not ENTITY_KEYS & data.keys():
        raise ValueError(f"{audited} must name its {' or '.join(sorted(ENTITY_KEYS))}")
    event = AuditEvent(
        action=audited,
        actor=actor or AuditActor.for_tenant_actor(ctx.actor),
        organization_id=ctx.organization_id,
        occurred_at=timezone.now(),
        reason=reason,
        metadata=data,
    )
    emit(event)
    return event
