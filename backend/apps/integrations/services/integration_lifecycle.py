"""Deactivate and reactivate an integration (RF-INT-06, RN-INT-14, 15, 18, Q-408, Q-426).

``deactivate_integration(ctx, integration_id)`` and ``reactivate_integration(ctx, integration_id)``
(an **inactive** one, which keeps its credentials). Who may call them (owner or admin,
``integration.deactivate``/``reactivate``) is the route's ``ActionPermission`` (T-INT-33), as in
SPEC-02's services. Disconnecting is T-INT-11; reactivating a disconnected one with a new
credential set calls the provider and is T-INT-34.

Every write runs in one transaction (design.md §3.3): ``ensure_writable``
(``organization_suspended`` if the organization is suspended, RN-INT-15), the integration
locked ``FOR NO KEY UPDATE`` (``selectors/integrations.py::lock_integration``; ``404`` for one of
another organization), the decision of ``domain/lifecycle.py`` (spec §10), the write and its event
in the audit.

- Deactivating sets ``status='inactive'`` and ``deactivated_at``. It touches nothing else: not the
  credential set, the account (still reserved by ``integration_account_reserved``, Q-423), the
  links nor the registers (RN-INT-14); they stop being usable for new charges by RN-INT-26.
- Reactivating an inactive one sets ``status='active'`` and clears ``deactivated_at``. The name must
  be free among the active integrations (Q-426): the database decides it
  (``integration_unique_active_name``) in a savepoint and the ``IntegrityError`` becomes ``400
  validation_error`` with ``name``: ``taken``, without ``full_clean`` (Q-229) and without changes.
- Reactivating a disconnected one without a new set is ``400 validation_error`` with
  ``credentials``: ``required`` (``CredentialsRequired``, spec §10), without changes nor events.
- Any other event the state does not admit is ``409 invalid_transition``; ``transition.rejected`` is
  emitted **after** the transaction, so its rollback does not take the event (design.md §3.3).

``transition.rejected`` of this module carries, besides SPEC-02's ``entity``/``entity_id``/
``status``/``event``, the ``*_id`` of the entity (here ``integration_id``): ``record_event``
requires it of every event but the per-organization re-encryption (design.md §6.4). ``_rejected``
is where that is built.
"""

from __future__ import annotations

import uuid

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.lifecycle import (
    CredentialsRequired,
    Entity,
    IntegrationEvent,
    decide_integration_event,
)
from apps.integrations.errors import InvalidTransition, credentials_required, name_taken
from apps.integrations.models import Integration
from apps.integrations.selectors.integrations import lock_integration
from apps.integrations.services.audit import audit_trigger, record_event

UNIQUE_ACTIVE_NAME = "integration_unique_active_name"
_STATE_FIELDS = ["status", "deactivated_at", "updated_at"]


def _metadata(integration: Integration) -> dict[str, object]:
    return {"integration_id": str(integration.pk)}


def _save_state(integration: Integration) -> bool:
    """Saves the state in a savepoint; ``False`` if the name is taken among the active ones."""
    try:
        with transaction.atomic():
            integration.save(update_fields=_STATE_FIELDS)
    except IntegrityError as error:
        diagnostics = getattr(error.__cause__, "diag", None)
        if getattr(diagnostics, "constraint_name", None) != UNIQUE_ACTIVE_NAME:
            raise  # any other integrity error is a bug
        return False
    return True


@audit_trigger(IntegrationsAuditAction.INTEGRATION_DEACTIVATED)
def deactivate_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    with transaction.atomic():
        ensure_writable(ctx)
        integration = lock_integration(ctx, integration_id)
        try:
            target = decide_integration_event(integration.status, IntegrationEvent.DEACTIVATE)
        except lifecycle.InvalidTransition as error:
            refused = error
        else:
            integration.status, integration.deactivated_at = target.value, timezone.now()
            # Inactive frees nothing: no constraint can refuse it.
            _save_state(integration)
            record_event(
                IntegrationsAuditAction.INTEGRATION_DEACTIVATED,
                ctx=ctx,
                metadata=_metadata(integration),
            )
            return integration
    raise _rejected(ctx, integration, refused)


@audit_trigger(
    IntegrationsAuditAction.INTEGRATION_REACTIVATED, IntegrationsAuditAction.TRANSITION_REJECTED
)
def reactivate_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    """An inactive integration with its credentials back to active (spec §10, Q-426)."""
    refusal: Exception
    with transaction.atomic():
        ensure_writable(ctx)
        integration = lock_integration(ctx, integration_id)
        try:
            target = decide_integration_event(integration.status, IntegrationEvent.REACTIVATE)
        except CredentialsRequired:
            refusal = credentials_required()
        except lifecycle.InvalidTransition as error:
            refusal = error
        else:
            integration.status, integration.deactivated_at = target.value, None
            if not _save_state(integration):
                raise name_taken()  # rolls back: the integration stays inactive
            metadata = {**_metadata(integration), "with_new_credentials": False}
            record_event(
                IntegrationsAuditAction.INTEGRATION_REACTIVATED, ctx=ctx, metadata=metadata
            )
            return integration
    # Raised outside the except blocks and the transaction: nothing chained, nothing rolled back.
    if isinstance(refusal, lifecycle.InvalidTransition):
        raise _rejected(ctx, integration, refusal)
    raise refusal


def _rejected(
    ctx: TenantContext, integration: Integration, refused: lifecycle.InvalidTransition
) -> InvalidTransition:
    """Emits ``transition.rejected`` (outside the transaction) and gives the ``409`` to raise.

    Its metadata names the entity twice on purpose: ``entity``/``entity_id`` as in SPEC-02, and the
    ``integration_id`` every event of this module carries (design.md §6.4, follow-up of #175).
    """
    metadata = {
        "entity": Entity.INTEGRATION.value,
        "entity_id": str(integration.pk),
        **_metadata(integration),
        "status": refused.status,
        "event": refused.event,
    }
    record_event(IntegrationsAuditAction.TRANSITION_REJECTED, ctx=ctx, metadata=metadata)
    return InvalidTransition()
