"""Edit, deactivate and reactivate a cash register ("Caja") (RN-INT-18, RN-INT-25; Q-413 a)).

``update_cash_register(ctx, cash_register_id, changes)``, ``deactivate(ctx, cash_register_id)`` and
``reactivate(ctx, cash_register_id)``. Who may call them (owner or admin,
``cash_register.update``/``deactivate``/``reactivate``) is the route's ``ActionPermission``
(RN-INT-25, AC-INT-21), as in the link's services. Creating a register may call the provider and is
``services/create_cash_register.py``, which takes the rule of the name (``clean_name``) from here.

Every write runs in one transaction (design.md §3.3): ``ensure_writable``
(``organization_suspended`` if the organization is suspended, RN-INT-15), the register locked
``FOR UPDATE`` inside ``bounded_lock_wait`` (``404 not_found`` for one of another organization, the
body of one that does not exist, RN-INT-09), the change and its event in the audit.

- Editing takes ``name`` only (design.md §6.1): any other key is ``400 validation_error`` with code
  ``unknown_field`` on that key (``provider_ref``, ``is_active``, ``branch_id``…), and nothing is
  written. The name is stored without spaces at both ends (``domain/names.py``), not empty and up to
  ``NAME_MAX_LENGTH``. Renaming never changes the provider's point of sale (there is no
  ``update_pos`` in the contract, design.md §4.6): ``provider_ref`` stays. Either state may be
  edited: spec §10 restricts only activity, as with a ``Branch``. An edit that changes nothing
  writes nothing. ``cash_register.updated`` names the changed fields, never their values.
- Deactivating sets ``is_active=false`` and ``deactivated_at``; reactivating sets them back. Neither
  calls the provider, and reactivating does not require the integration, the ``Branch`` nor the link
  to be active (Q-431 b) restricts creation only): what is reactivated over something inactive stays
  unusable (RN-INT-26, AC-INT-46). The decision is
  ``domain/lifecycle.py::decide_cash_register_event`` (spec §10, Q-413 a)).

The name is unique, without case, among the active registers of one ``Branch`` + integration
(``cash_register_unique_active_name``, Q-413 a)). The database decides it, in a savepoint, as
SPEC-02 does for a ``Branch``: checking first and writing after would let two requests through.
Editing onto a taken name is ``409 conflict`` (design.md §6.1); reactivating onto one is ``400
validation_error`` with ``name``: ``taken`` and the register stays inactive (design.md §6.1, §6.2).
Neither is audited. Any other integrity error is a bug and goes up as is.

Deactivating an inactive register or reactivating an active one is ``409 invalid_transition``;
``transition.rejected`` is emitted **after** the transaction, so its rollback does not take the
event (design.md §3.3), with ``entity``/``entity_id`` as SPEC-02's and the ``cash_register_id``
every event of this module carries (design.md §6.4).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, NotFound, ValidationError

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.field_validation import is_storable
from apps.integrations.domain.lifecycle import ActivityEvent, Entity, decide_cash_register_event
from apps.integrations.domain.names import normalize_name
from apps.integrations.errors import InvalidTransition
from apps.integrations.models import CashRegister
from apps.integrations.models.cash_register import NAME_MAX_LENGTH
from apps.integrations.selectors.cash_registers import CASH_REGISTER_NOT_FOUND
from apps.integrations.services.audit import audit_trigger, record_event
from apps.tenancy.services.fields import unknown_field_errors

UNIQUE_ACTIVE_NAME = "cash_register_unique_active_name"
UPDATE_FIELDS = ("name",)
NAME_TAKEN = "Ya hay una caja activa con ese nombre en esa sucursal e integración."
TAKEN = "taken"
_STATE_FIELDS = ["is_active", "deactivated_at"]


class CashRegisterConflict(APIException):
    """``409 conflict``: the name is used by an active register of the same link (Q-413 a))."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = NAME_TAKEN


def _error(message: str, code: str) -> list[ErrorDetail]:
    return [ErrorDetail(message, code=code)]


def clean_name(value: object, errors: dict[str, list[ErrorDetail]]) -> str:
    """The name as it is stored; empty, with its error in ``errors``, if it is not valid."""
    if not isinstance(value, str) or not is_storable(value):
        errors["name"] = _error("Tiene que ser un texto.", "invalid")
    elif not (name := normalize_name(value)):
        errors["name"] = _error("El nombre es obligatorio.", "blank")
    elif len(name) > NAME_MAX_LENGTH:
        errors["name"] = _error(f"Como máximo {NAME_MAX_LENGTH} caracteres.", "max_length")
    else:
        return name
    return ""


def clean_changes(changes: Mapping[str, object]) -> dict[str, str]:
    """The normalized values of an edit; ``ValidationError`` with every wrong field."""
    errors = unknown_field_errors(changes, UPDATE_FIELDS)
    cleaned: dict[str, str] = {}
    if "name" in changes:
        cleaned["name"] = clean_name(changes["name"], errors)
    if errors:
        raise ValidationError(errors)
    return cleaned


@audit_trigger(IntegrationsAuditAction.CASH_REGISTER_UPDATED)
def update_cash_register(
    ctx: TenantContext, cash_register_id: uuid.UUID, changes: Mapping[str, object]
) -> CashRegister:
    """Renames the register; its provider reference stays (design.md §4.6)."""
    cleaned = clean_changes(changes)
    with transaction.atomic():
        ensure_writable(ctx)
        register = _lock(ctx, cash_register_id)
        changed = [field for field, value in cleaned.items() if getattr(register, field) != value]
        if not changed:
            return register
        for field in changed:
            setattr(register, field, cleaned[field])
        if not _save(register, changed):
            raise CashRegisterConflict
        metadata = {**_metadata(register), "changed_fields": changed}
        record_event(IntegrationsAuditAction.CASH_REGISTER_UPDATED, ctx=ctx, metadata=metadata)
    return register


@audit_trigger(IntegrationsAuditAction.CASH_REGISTER_DEACTIVATED)
def deactivate(ctx: TenantContext, cash_register_id: uuid.UUID) -> CashRegister:
    return _change(ctx, cash_register_id, ActivityEvent.DEACTIVATE)


@audit_trigger(IntegrationsAuditAction.CASH_REGISTER_REACTIVATED)
def reactivate(ctx: TenantContext, cash_register_id: uuid.UUID) -> CashRegister:
    """The same register back to active, without the provider; its name must be free (Q-413 a))."""
    return _change(ctx, cash_register_id, ActivityEvent.REACTIVATE)


_EVENTS = {
    ActivityEvent.DEACTIVATE: IntegrationsAuditAction.CASH_REGISTER_DEACTIVATED,
    ActivityEvent.REACTIVATE: IntegrationsAuditAction.CASH_REGISTER_REACTIVATED,
}


def _change(ctx: TenantContext, cash_register_id: uuid.UUID, event: ActivityEvent) -> CashRegister:
    with transaction.atomic():
        ensure_writable(ctx)
        register = _lock(ctx, cash_register_id)
        try:
            active = decide_cash_register_event(register.is_active, event)
        except lifecycle.InvalidTransition as error:
            refused = error
        else:
            register.is_active = active
            register.deactivated_at = None if active else timezone.now()
            # Deactivating frees the name, so only a reactivation can find it taken.
            if not _save(register, _STATE_FIELDS):
                raise ValidationError({"name": _error(NAME_TAKEN, TAKEN)})
            record_event(_EVENTS[event], ctx=ctx, metadata=_metadata(register))
            return register
    raise _rejected(ctx, register, refused)


def _lock(ctx: TenantContext, cash_register_id: uuid.UUID) -> CashRegister:
    with bounded_lock_wait():
        registers = CashRegister.objects.for_tenant(ctx).select_for_update()
        register = registers.filter(pk=cash_register_id).first()
    if register is None:
        raise NotFound(CASH_REGISTER_NOT_FOUND)
    return register


def _save(register: CashRegister, fields: list[str]) -> bool:
    """Saves ``fields`` in a savepoint; ``False`` if the name is taken among the active ones."""
    try:
        with transaction.atomic():
            register.save(update_fields=[*fields, "updated_at"])
    except IntegrityError as error:
        diagnostics = getattr(error.__cause__, "diag", None)
        if getattr(diagnostics, "constraint_name", None) != UNIQUE_ACTIVE_NAME:
            raise  # any other integrity error is a bug
        return False
    return True


def _metadata(register: CashRegister) -> dict[str, object]:
    return {"cash_register_id": str(register.pk)}


def _rejected(
    ctx: TenantContext, register: CashRegister, refused: lifecycle.InvalidTransition
) -> InvalidTransition:
    """Emits ``transition.rejected`` (outside the transaction) and gives the ``409`` to raise."""
    metadata = {
        "entity": Entity.CASH_REGISTER.value,
        "entity_id": str(register.pk),
        **_metadata(register),
        "status": refused.status,
        "event": refused.event,
    }
    record_event(IntegrationsAuditAction.TRANSITION_REJECTED, ctx=ctx, metadata=metadata)
    return InvalidTransition()
