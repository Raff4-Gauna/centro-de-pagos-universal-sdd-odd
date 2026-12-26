"""Deactivate, reactivate and disconnect an integration (RF-INT-06, RN-INT-14, 15, 18, 24).

``deactivate_integration(ctx, integration_id)``, ``reactivate_integration(ctx, integration_id)``
(an **inactive** one, which keeps its credentials), ``reactivate_with_credentials(ctx,
integration_id, *, credentials)`` (a **disconnected** one, with a new set; Q-427) and
``disconnect_integration(ctx, integration_id)`` (Q-408). Who may call them (owner or admin,
``integration.deactivate``/``reactivate``/``disconnect``) is the route's ``ActionPermission``
(``api/integration_lifecycle.py``), as in SPEC-02's services.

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
- Reactivating a disconnected one with a new set (design.md §4.3) is the only one that calls the
  provider, outside any transaction and after everything that can be refused without it: a
  suspended organization, one that is not disconnected (``409 invalid_transition``), the set
  against the schema field by field and then ``validate_fields`` (``writes.checked_credentials``)
  and the name already taken. ``decide_save`` decides with the account the integration kept
  (RN-INT-22, Q-427). Then one transaction: if the integration is not in the same disconnection
  with the same account, another write won (``409 conflict``); otherwise it turns active with the
  state of the test (``account_unconfirmed`` if the known account was not confirmed, Q-430 a)), in
  a savepoint where the constraints decide the name (``400`` ``taken``) and the account, reserved
  again (``409 account_already_connected``), and its new set is inserted, sealed with the active
  key. Events: ``integration.reactivated`` (``with_new_credentials=true``) and
  ``integration.connection_status_changed``. A refusal leaves it disconnected, without a set.
  The set is a new row that starts at version 1, like the one the disconnection deleted: tell two
  sets apart by their id too, never by the version alone (``replace_credentials.py`` does).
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
from collections.abc import Sequence
from datetime import datetime

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.common.logging import get_logger
from apps.common.tenancy.context import OrgStatus, TenantContext, UserActor
from apps.common.tenancy.errors import OrganizationSuspended
from apps.common.tenancy.locks import bounded_lock_wait, ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.connection import Reject, Save, decide_save
from apps.integrations.domain.lifecycle import (
    CredentialsRequired,
    Entity,
    IntegrationEvent,
    decide_integration_event,
)
from apps.integrations.engine import IntegrationContext, ProviderEnvironment
from apps.integrations.errors import (
    AccountAlreadyConnected,
    IntegrationChangedMeanwhile,
    InvalidTransition,
    credentials_required,
    field_data_refused,
    integration_not_found,
    name_taken,
    save_rejected,
)
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.models.integration import IntegrationConnectionStatus
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import get_integration, lock_integration
from apps.integrations.services import writes
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.auth_failure import CONNECTION_STATUS_CHANGED_EVENT, StatusOrigin
from apps.integrations.services.create_integration import (
    ACCOUNT_RESERVED,
    UNIQUE_ACTIVE_NAME,
    name_is_free,
)
from apps.integrations.services.ports import get_pending_charges_port
from apps.integrations.services.resolve_context import migrated_configuration

REACTIVATE_OPERATION = "reactivate"
_STATE_FIELDS = ["status", "deactivated_at", "updated_at"]
_DISCONNECT_FIELDS = [
    *_STATE_FIELDS,
    "disconnected_at",
    "connection_status",
    "connection_reason",
    "connection_checked_at",
    "account_unconfirmed",
]
_REACTIVATE_FIELDS = [*_DISCONNECT_FIELDS, "account_id"]

logger = get_logger(__name__)


class PendingCharges(APIException):
    """Disconnecting an integration with ``pending`` charges (RN-INT-24, design.md §6.2)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "pending_charges"
    default_detail = "La integración tiene cobros pendientes."


def _metadata(integration: Integration) -> dict[str, object]:
    return {"integration_id": str(integration.pk)}


def _save_state(
    integration: Integration,
    fields: Sequence[str] = _STATE_FIELDS,
    refusals: Sequence[str] = (UNIQUE_ACTIVE_NAME,),
) -> str | None:
    """Saves ``fields`` in a savepoint; the constraint of ``refusals`` that refused, if any."""
    try:
        with transaction.atomic():
            integration.save(update_fields=list(fields))
    except IntegrityError as error:
        refused = writes.refused_constraint(error)
        if refused not in refusals:
            raise  # any other integrity error is a bug
        return refused
    return None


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
            if _save_state(integration) is not None:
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


def reactivate_with_credentials(
    ctx: TenantContext, integration_id: uuid.UUID, *, credentials: object
) -> Integration:
    """A disconnected integration back to active with a new, tested set (design.md §4.3, Q-427).

    The triggers of its two events are ``reactivate_integration`` and ``auth_failure``'s report
    (one function per action).
    """
    actor = ctx.actor
    if not isinstance(actor, UserActor):
        raise TypeError("an integration is reactivated with credentials by a user (updated_by)")
    if ctx.organization_status is OrgStatus.SUSPENDED:
        raise OrganizationSuspended  # before the provider; ensure_writable stays the authority
    integration = get_integration(ctx, integration_id)
    _refuse_unless_disconnected(ctx, integration)
    if credentials is None:
        raise credentials_required()
    adapter_cls = registered_adapter(integration, operation=REACTIVATE_OPERATION)  # Q-422 a)
    environment = ProviderEnvironment(integration.environment)
    values = writes.checked_credentials(adapter_cls, credentials, environment=environment)
    if not name_is_free(ctx, integration.name):
        raise name_taken()
    with field_data_refused():  # 409 field_data_outdated (design.md §12.4)
        configuration = migrated_configuration(adapter_cls, integration)

    candidate = IntegrationContext(
        integration_id=integration.pk,
        organization_id=ctx.organization_id,
        environment=environment,
        account_id=integration.account_id,
        credentials=writes.candidate_credentials(values),
        configuration=configuration,
    )
    outcome = writes.run_connection_test(
        adapter_cls, candidate, operation=REACTIVATE_OPERATION, integration_id=integration.pk
    )
    decision = decide_save(outcome, integration.account_id)
    if isinstance(decision, Reject):
        raise save_rejected(decision.code, decision.reason)

    refused: str | None = None
    with transaction.atomic():
        ensure_writable(ctx)
        locked = lock_integration(ctx, integration.pk)
        unchanged = _disconnection(locked) == _disconnection(integration)
        if unchanged:
            from_status, now = locked.connection_status, timezone.now()
            refused = _save_reactivated(locked, decision, now)
            if refused is None:
                schema = adapter_cls.field_schema
                columns = writes.sealed_set_fields(
                    ctx.organization_id,
                    locked.pk,
                    schema.credentials,
                    values,
                    schema_version=schema.version,
                    now=now,
                )
                CredentialSet.objects.for_tenant(ctx).create(
                    integration=locked, version=1, updated_by_id=actor.user_id, **columns
                )
                change = _record_reactivated(ctx, locked, from_status)
    # Raised outside the except block and the transaction: the database message is not chained.
    if not unchanged:
        raise IntegrationChangedMeanwhile()
    if refused is not None:
        raise AccountAlreadyConnected() if refused == ACCOUNT_RESERVED else name_taken()
    log = logger.bind(integration_id=str(locked.pk), provider_code=locked.provider_code)
    log.info(CONNECTION_STATUS_CHANGED_EVENT, **change)
    return locked


def _refuse_unless_disconnected(ctx: TenantContext, integration: Integration) -> None:
    """``409 invalid_transition`` + ``transition.rejected``: a set is never silently ignored."""
    try:
        decide_integration_event(integration.status, IntegrationEvent.REACTIVATE_WITH_CREDENTIALS)
    except lifecycle.InvalidTransition as error:
        refusal = _rejected(ctx, integration, error)
    else:
        return
    raise refusal  # outside the except block: nothing chained


def _disconnection(integration: Integration) -> tuple[object, ...]:
    """What the test was made on: a later disconnection or a new account is another one."""
    return (integration.status, integration.disconnected_at, integration.account_id)


def _save_reactivated(integration: Integration, decision: Save, now: datetime) -> str | None:
    """Active with the state the test decided; the constraint that refused it, if any."""
    integration.status = lifecycle.IntegrationStatus.ACTIVE.value
    integration.deactivated_at = integration.disconnected_at = None
    writes.apply_save(integration, decision, now=now)
    return _save_state(integration, _REACTIVATE_FIELDS, (UNIQUE_ACTIVE_NAME, ACCOUNT_RESERVED))


def _record_reactivated(
    ctx: TenantContext, integration: Integration, from_status: str
) -> dict[str, object]:
    """The two events; the change of status (it always changes) for the log after the commit."""
    metadata = _metadata(integration)
    record_event(
        IntegrationsAuditAction.INTEGRATION_REACTIVATED,
        ctx=ctx,
        metadata={**metadata, "with_new_credentials": True},
    )
    change: dict[str, object] = {
        "from_status": from_status,
        "to_status": integration.connection_status,
        "reason": integration.connection_reason,
        "origin": StatusOrigin.TEST.value,
    }
    record_event(
        IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED,
        ctx=ctx,
        metadata={**metadata, **change, "operation": REACTIVATE_OPERATION},
    )
    return change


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
