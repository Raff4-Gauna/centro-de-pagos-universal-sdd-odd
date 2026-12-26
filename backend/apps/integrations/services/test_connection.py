"""Test an integration's connection on demand (RF-INT-05, RN-INT-10, RN-INT-21, design.md §4.4).

``run_manual_connection_test(ctx, integration_id)``. Who may call it (owner or admin,
``integration.test_connection``, ``WRITE``) and its throttle are the route's (T-INT-29). Steps:

1. A suspended organization is refused at once (``organization_suspended``, Q-417 a)), before the
   provider is called; ``ensure_writable`` in step 5 stays the authority.
2. The integration ``for_tenant(ctx)`` (another organization's is ``404``). A disconnected one
   has no set to test: ``409 invalid_transition`` and ``transition.rejected`` (spec §10).
3. The id and version of its credential set, read before the set is decrypted; its adapter (out of
   the registry, ``409 provider_not_registered`` before anything is decrypted,
   ``selectors/catalog.py::registered_adapter``, Q-422 a)); then its context
   (``resolve_integration_context``, design.md §4.8). A disconnection between the two reads is the
   same ``409 invalid_transition``.
4. ``test_connection`` outside any transaction (``writes.run_connection_test``, which logs
   ``integrations.connection_test`` with ``operation=manual``); the adapter receives nothing else
   (AC-INT-14).
5. One transaction: ``ensure_writable``, the integration locked; if its set is no longer that
   one the result is of credentials that are gone (replaced, or deleted by a disconnection and
   loaded again by a reactivation: a new row at version 1 again, AC-INT-45): it is
   discarded (``integrations.connection_test`` with ``result=stale``) and the answer is ``409
   conflict`` (RN-INT-10). Otherwise
   ``decide_manual_test`` with the account the locked row knows (design.md §4.2) and its state
   written in a savepoint: a returned account that ``integration_account_reserved`` refuses is
   not stored, the state becomes ``connection_error`` with ``account_already_connected``
   (AC-INT-36). ``credentials_invalid`` stores the reason ``auth_invalid``, the one the module
   answers for a refused set (design.md §4.6, §6.2). A change of status emits
   ``integration.connection_status_changed`` (``origin=test``, ``operation=manual``); a test
   that leaves the status is not audited (Q-419 a)).
6. After the transaction: the log of the change and, if the decision carries one, its ``409``
   (``account_mismatch``, ``account_already_connected``), so the rollback does not take the state
   (design.md §4.2). The answer is the integration as it was written.

The audit trigger of ``integration.connection_status_changed`` is ``report_provider_auth_error``
(one function per action, ``services/audit.py``); this service emits the same action through
``record_event`` without registering a second one. No credential value reaches a log, an event
or an error (C-06): the ``reason`` is the engine's closed list or this module's (design.md §6.2).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.common.logging import get_logger
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.errors import OrganizationSuspended
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.connection import (
    Apply,
    AuthInvalid,
    Outcome,
    account_taken_on_manual_test,
    decide_manual_test,
)
from apps.integrations.domain.errors import ConnectionTestFailedReason
from apps.integrations.domain.lifecycle import (
    Entity,
    IntegrationEvent,
    IntegrationStatus,
    decide_integration_event,
)
from apps.integrations.engine import IntegrationContext, Operation
from apps.integrations.errors import field_data_refused, save_rejected
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import get_integration, lock_integration
from apps.integrations.services import writes
from apps.integrations.services.audit import record_event
from apps.integrations.services.auth_failure import CONNECTION_STATUS_CHANGED_EVENT, StatusOrigin
from apps.integrations.services.integration_lifecycle import _rejected
from apps.integrations.services.resolve_context import (
    IntegrationWithoutCredentials,
    resolve_integration_context,
)

OPERATION = "manual"
_RESOLVE_OPERATION = Operation.TEST_CONNECTION.value
STALE = "stale"
ACCOUNT_RESERVED = "integration_account_reserved"
_FIELDS = [
    "connection_status",
    "connection_reason",
    "connection_checked_at",
    "account_id",
    "account_unconfirmed",
    "updated_at",
]

_TEST = IntegrationEvent.TEST_CONNECTION
_DISCONNECTED = IntegrationStatus.DISCONNECTED.value

logger = get_logger(__name__)


class CredentialsChanged(APIException):
    """``409 conflict``: the set changed while the provider answered (RN-INT-10, design.md §4.4)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "Las credenciales cambiaron mientras se probaba la conexión; probá de nuevo."


def run_manual_connection_test(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    if ctx.organization_status is OrgStatus.SUSPENDED:
        raise OrganizationSuspended
    integration = get_integration(ctx, integration_id)
    _refuse_untestable(ctx, integration, integration.status)
    tested = _stored_set(ctx, integration.pk)
    adapter_cls = None if tested is None else registered_adapter(integration, operation=OPERATION)
    context = None if adapter_cls is None else _context(ctx, integration.pk)
    if adapter_cls is None or context is None:  # disconnected since the first read: spec §10
        gone = lifecycle.InvalidTransition(Entity.INTEGRATION, _DISCONNECTED, _TEST.value)
        raise _rejected(ctx, integration, gone)
    outcome = writes.run_connection_test(
        adapter_cls, context, operation=OPERATION, integration_id=integration.pk
    )

    decision: Apply | None = None
    from_status = integration.connection_status
    with transaction.atomic():
        ensure_writable(ctx)
        locked = lock_integration(ctx, integration.pk)
        if _stored_set(ctx, locked.pk) == tested:
            from_status = locked.connection_status
            decision = _write(locked, decide_manual_test(_normalized(outcome), locked.account_id))
            if locked.connection_status != from_status:
                record_event(
                    IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED,
                    ctx=ctx,
                    metadata=_changed(locked, from_status),
                )
    log = logger.bind(integration_id=str(locked.pk), provider_code=locked.provider_code)
    if decision is None:  # the set is no longer the one tested: its result is discarded
        log.info(writes.CONNECTION_TEST_EVENT, operation=OPERATION, result=STALE, reason=None)
        raise CredentialsChanged()
    if locked.connection_status != from_status:
        log.info(CONNECTION_STATUS_CHANGED_EVENT, **_changed(locked, from_status, audit=False))
    if decision.error is not None:
        raise save_rejected(decision.error, None)
    return locked


def _refuse_untestable(ctx: TenantContext, integration: Integration, current: str) -> None:
    """``409 invalid_transition`` + ``transition.rejected`` (outside any transaction) if not."""
    try:
        decide_integration_event(current, _TEST)
    except lifecycle.InvalidTransition as error:
        refusal = _rejected(ctx, integration, error)
    else:
        return
    raise refusal  # outside the except block: nothing chained


def _context(ctx: TenantContext, integration_id: uuid.UUID) -> IntegrationContext | None:
    """The decrypted context of the set; ``None`` if a disconnection deleted it meanwhile.

    Stored data that can't be carried is ``409 field_data_outdated`` (design.md §12.4).
    """
    try:
        with field_data_refused():
            return resolve_integration_context(ctx, integration_id, operation=_RESOLVE_OPERATION)
    except IntegrationWithoutCredentials:
        return None


def _normalized(outcome: Outcome) -> Outcome:
    """``AuthInvalid`` with the module's ``auth_invalid``, not the engine's reason (§4.6, §6.2).

    The other reasons are the engine's closed list, stored as they come (design.md §6.2).
    """
    if isinstance(outcome, AuthInvalid):
        return AuthInvalid(ConnectionTestFailedReason.AUTH_INVALID.value)
    return outcome


def _stored_set(ctx: TenantContext, integration_id: uuid.UUID) -> tuple[uuid.UUID, int] | None:
    """The id and version of the integration's set, still sealed; ``None`` if it has none."""
    stored: tuple[uuid.UUID, int] | None = (
        CredentialSet.objects.for_tenant(ctx)
        .filter(integration_id=integration_id)
        .values_list("id", "version")
        .first()
    )
    return stored


def _write(integration: Integration, decision: Apply) -> Apply:
    """Writes ``decision``; a returned account already taken becomes ``account_already_connected``.

    The write runs in a savepoint: the unique index refuses a taken account (AC-INT-36) and only
    that write is rolled back; the state is written again without the account.
    """
    account, unconfirmed = integration.account_id, integration.account_unconfirmed
    now = timezone.now()
    _apply(integration, decision, now=now)
    try:
        with transaction.atomic():
            integration.save(update_fields=_FIELDS)
    except IntegrityError as error:
        if writes.refused_constraint(error) != ACCOUNT_RESERVED:
            raise  # any other integrity error is a bug
    else:
        return decision
    integration.account_id, integration.account_unconfirmed = account, unconfirmed
    taken = account_taken_on_manual_test()
    _apply(integration, taken, now=now)
    integration.save(update_fields=_FIELDS)  # the account is the stored one: nothing refuses it
    return taken


def _apply(integration: Integration, decision: Apply, *, now: datetime) -> None:
    """The state of a test on demand (design.md §4.2); ``None`` leaves account and mark as is."""
    integration.connection_status = decision.connection_status.value
    integration.connection_reason = decision.reason
    integration.connection_checked_at = now
    if decision.account_id is not None:
        integration.account_id = decision.account_id
    if decision.account_unconfirmed is not None:
        integration.account_unconfirmed = decision.account_unconfirmed


def _changed(
    integration: Integration, from_status: str | None, *, audit: bool = True
) -> dict[str, object]:
    """What the event and the log of a change of status carry: ids and closed values only."""
    fields: dict[str, object] = {
        "from_status": from_status,
        "to_status": integration.connection_status,
        "reason": integration.connection_reason,
        "origin": StatusOrigin.TEST.value,
    }
    if audit:
        return {"integration_id": str(integration.pk), **fields, "operation": OPERATION}
    return fields
