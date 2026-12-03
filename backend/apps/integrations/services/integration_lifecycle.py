"""Deactivate, reactivate and disconnect an integration (RF-INT-06, RN-INT-14, 15, 18, 24).

``deactivate_integration(ctx, integration_id)``, ``reactivate_integration(ctx, integration_id)``
(an **inactive** one, which keeps its credentials) and ``disconnect_integration(ctx,
integration_id)`` (Q-408). Who may call them (owner or admin, ``integration.deactivate``/
``reactivate``/``disconnect``) is the route's ``ActionPermission`` (T-INT-33), as in SPEC-02's
services. Reactivating a disconnected one with a new credential set calls the provider and is
T-INT-34.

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
- Disconnecting (design.md §4.5) locks the integration ``FOR UPDATE``, not ``FOR NO KEY UPDATE``:
  it conflicts with the ``FOR KEY SHARE`` a new charge takes (SPEC-06), so the check of ``pending``
  charges and the delete never interleave with one (RN-INT-24). It asks
  ``services/ports.py::PendingChargesPort``; with ``pending`` charges it is ``409 pending_charges``
  without changes nor events. Otherwise it deletes the credential set, sets ``disconnected``,
  ``disconnected_at``, ``deactivated_at`` if it was active (an inactive one keeps its own), and the
  connection back to ``unverified`` (Q-425) with no reason, check date nor unconfirmed account;
  ``account_id`` stays, no longer reserved (``integration_account_reserved`` skips a disconnected
  one, Q-423, Q-427). Links, registers and history do not change.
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
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.lifecycle import (
    CredentialsRequired,
    Entity,
    IntegrationEvent,
    decide_integration_event,
)
from apps.integrations.errors import (
    InvalidTransition,
    credentials_required,
    integration_not_found,
    name_taken,
)
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.models.integration import IntegrationConnectionStatus
from apps.integrations.selectors.integrations import lock_integration
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.ports import get_pending_charges_port

UNIQUE_ACTIVE_NAME = "integration_unique_active_name"
_STATE_FIELDS = ["status", "deactivated_at", "updated_at"]
_DISCONNECT_FIELDS = [
    *_STATE_FIELDS,
    "disconnected_at",
    "connection_status",
    "connection_reason",
    "connection_checked_at",
    "account_unconfirmed",
]


class PendingCharges(APIException):
    """Disconnecting an integration with ``pending`` charges (RN-INT-24, design.md §6.2)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "pending_charges"
    default_detail = "La integración tiene cobros pendientes."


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


@audit_trigger(IntegrationsAuditAction.INTEGRATION_DISCONNECTED)
def disconnect_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    """Deletes the credential set of an integration without ``pending`` charges (§4.5)."""
    with transaction.atomic():
        ensure_writable(ctx)
        integration = _lock_for_disconnect(ctx, integration_id)
        try:
            target = decide_integration_event(integration.status, IntegrationEvent.DISCONNECT)
        except lifecycle.InvalidTransition as error:
            refused = error
        else:
            pending = get_pending_charges_port().has_pending_charges(ctx, integration.pk)
            if not isinstance(pending, bool):
                raise TypeError("PendingChargesPort.has_pending_charges must answer a bool")
            if pending:
                raise PendingCharges()  # nothing written yet: nothing to roll back
            CredentialSet.objects.for_tenant(ctx).filter(integration_id=integration.pk).delete()
            now = timezone.now()
            if integration.deactivated_at is None:  # it was active
                integration.deactivated_at = now
            integration.status, integration.disconnected_at = target.value, now
            integration.connection_status = IntegrationConnectionStatus.UNVERIFIED.value
            integration.connection_reason = integration.connection_checked_at = None
            integration.account_unconfirmed = False
            # account_id stays (Q-427). A disconnected one takes no name nor account: no
            # constraint of a valid row refuses it, and any IntegrityError is a bug.
            integration.save(update_fields=_DISCONNECT_FIELDS)
            record_event(
                IntegrationsAuditAction.INTEGRATION_DISCONNECTED,
                ctx=ctx,
                metadata=_metadata(integration),
            )
            return integration
    raise _rejected(ctx, integration, refused)


def _lock_for_disconnect(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    """The row ``FOR UPDATE``: it waits for, and blocks, a new charge's ``FOR KEY SHARE`` (§4.5)."""
    with bounded_lock_wait():
        integrations = Integration.objects.for_tenant(ctx).select_for_update()
        integration = integrations.filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    return integration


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
