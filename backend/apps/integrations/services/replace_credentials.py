"""Replace an integration's credential set (RF-INT-04, RN-INT-06, RN-INT-19, RN-INT-22, §4.3).

``replace_credentials(ctx, integration_id, *, credentials)``. Who may call it (owner or admin,
``integration.replace_credentials``, ``WRITE``) is the route's (T-INT-32); the organization is
always ``ctx``'s (RN-INT-09) and ``updated_by`` its user. Steps (design.md §4.3):

0. A suspended organization is refused at once (``organization_suspended``, Q-417 a)), before the
   provider is called; ``ensure_writable`` in step 4 stays the authority.
1. The integration ``for_tenant(ctx)`` (another organization's is ``404``). A disconnected one has
   no set to replace: ``409 invalid_transition`` and ``transition.rejected`` (spec §10; it is
   reactivated with a new set, T-INT-34). The new set is checked whole against the adapter's
   schema, field by field and then ``validate_fields`` (``writes.checked_credentials``): any error
   is ``400 validation_error`` and nobody is called (RN-INT-07).
2. What the set is now: the integration's status and account and the id and version of its set,
   read still sealed. A set gone since step 1 (a disconnection) is ``409 conflict``, nobody called.
3. ``test_connection`` of the new set in memory, outside any transaction, with the integration's
   environment, account and configuration (``operation=replace``), and ``decide_save`` with the
   known account (design.md §4.2): a ``Reject`` keeps the set, the state and the account as they
   were (``400 connection_test_failed``, ``409 account_mismatch``; AC-INT-31, AC-INT-37).
4. One transaction: ``ensure_writable``, the integration locked ``FOR NO KEY UPDATE``. If its
   status, its account, or the id or version of its set changed since step 2, another write won:
   ``409 conflict`` and nothing written (RN-INT-06; the client loads the set again). The id tells
   apart the set of a reactivation, a new row at version 1 again (T-INT-34). Otherwise, in a
   savepoint, the connection state ``decide_save`` gave (``writes.apply_save``) and **one**
   ``UPDATE`` of the set row: sealed with the active key (AC-INT-44), its public fields, the names
   of its secret ones, ``version + 1``, ``credentials_updated_at`` and ``updated_by``. A returned
   account that ``integration_account_reserved`` refuses rolls the savepoint back: ``409
   account_already_connected`` after the transaction, nothing saved (RN-INT-19).
5. Events in that transaction: ``integration.credentials_replaced`` (``version``) and, only if the
   status changed, ``integration.connection_status_changed`` (``origin=test``,
   ``operation=replace``; Q-419 a)), whose trigger is ``report_provider_auth_error`` (one function
   per action). After it, the log of the change.

A resolution that runs meanwhile reads the old row or the new one, whole (MVCC and one
``UPDATE``, AC-INT-09). The version only grows on the same row, and a reactivation inserts another
row: an auth error reported for an older version or another row is never applied to the current set
(``auth_failure.py`` compares the id and the version). An unreachable provider stores the
set with ``connection_error`` and, with a known account, ``account_unconfirmed`` (Q-430 a),
AC-INT-45). No credential value reaches a log, an event or an error (C-06).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.common.logging import get_logger
from apps.common.tenancy.context import OrgStatus, TenantContext, UserActor
from apps.common.tenancy.errors import OrganizationSuspended
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain import lifecycle
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.connection import Outcome, Reject, Save, decide_save
from apps.integrations.domain.field_validation import CleanValue
from apps.integrations.domain.lifecycle import IntegrationEvent, decide_integration_event
from apps.integrations.engine import (
    BaseAdapter,
    IntegrationContext,
    ProviderEnvironment,
)
from apps.integrations.errors import AccountAlreadyConnected, field_data_refused, save_rejected
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import get_integration, lock_integration
from apps.integrations.services import writes
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.auth_failure import CONNECTION_STATUS_CHANGED_EVENT, StatusOrigin
from apps.integrations.services.integration_lifecycle import _rejected
from apps.integrations.services.resolve_context import migrated_configuration

OPERATION = "replace"
ACCOUNT_RESERVED = "integration_account_reserved"
_FIELDS = [
    "connection_status",
    "connection_reason",
    "connection_checked_at",
    "account_id",
    "account_unconfirmed",
    "updated_at",
]

logger = get_logger(__name__)


class CredentialsReplacedMeanwhile(APIException):
    """``409 conflict``: another write changed the integration while the set was tested (§4.3)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "La integración cambió mientras se probaba el juego nuevo; cargalo de nuevo."


@dataclass(frozen=True, slots=True)
class ReplacedCredentials:
    """The integration as written and what its test answered (the ``200`` shows both, T-INT-32)."""

    integration: Integration
    outcome: Outcome


@dataclass(frozen=True, slots=True)
class _SetSeen:
    """Which set it is: a reactivated integration has a new row, at version 1 again (T-INT-34)."""

    id: uuid.UUID
    version: int


@dataclass(frozen=True, slots=True)
class _Seen:
    """What step 4 compares under the lock: status, account, and id and version of the set."""

    status: str
    account_id: str | None
    credential_set: _SetSeen | None


@audit_trigger(IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REPLACED)
def replace_credentials(
    ctx: TenantContext, integration_id: uuid.UUID, *, credentials: object
) -> ReplacedCredentials:
    actor = ctx.actor
    if not isinstance(actor, UserActor):
        raise TypeError("credentials are replaced by a user (updated_by)")
    if ctx.organization_status is OrgStatus.SUSPENDED:
        raise OrganizationSuspended
    integration = get_integration(ctx, integration_id)
    _refuse_unreplaceable(ctx, integration)
    adapter_cls = registered_adapter(integration, operation=OPERATION)  # Q-422 a)
    environment = ProviderEnvironment(integration.environment)
    values = writes.checked_credentials(adapter_cls, credentials, environment=environment)
    stored_set = _stored_set(ctx, integration.pk)
    if stored_set is None:  # disconnected since the first read
        raise CredentialsReplacedMeanwhile()
    seen = _Seen(integration.status, integration.account_id, stored_set)

    outcome = writes.run_connection_test(
        adapter_cls,
        _candidate(ctx, integration, adapter_cls, environment, values),
        operation=OPERATION,
        integration_id=integration.pk,
    )
    decision = decide_save(outcome, seen.account_id)
    if isinstance(decision, Reject):
        raise save_rejected(decision.code, decision.reason)

    written: int | None = None
    with transaction.atomic():
        ensure_writable(ctx)
        locked = lock_integration(ctx, integration.pk)
        current = _Seen(locked.status, locked.account_id, _stored_set(ctx, locked.pk))
        from_status = locked.connection_status
        if current == seen:
            now = timezone.now()
            schema = adapter_cls.field_schema
            columns = writes.sealed_set_fields(
                ctx.organization_id,
                locked.pk,
                schema.credentials,
                values,
                schema_version=schema.version,
                now=now,
            )
            columns["updated_by_id"] = actor.user_id
            written = _write(ctx, locked, decision, stored_set, columns, now=now)
        if written is not None:
            _record(ctx, locked, written, from_status)
    if current != seen:
        raise CredentialsReplacedMeanwhile()
    if written is None:
        raise AccountAlreadyConnected()  # outside the except block: nothing chained
    if locked.connection_status != from_status:
        log = logger.bind(integration_id=str(locked.pk), provider_code=locked.provider_code)
        log.info(CONNECTION_STATUS_CHANGED_EVENT, **_changed(locked, from_status))
    return ReplacedCredentials(integration=locked, outcome=outcome)


def _refuse_unreplaceable(ctx: TenantContext, integration: Integration) -> None:
    """``409 invalid_transition`` + ``transition.rejected`` (outside any transaction) if not."""
    try:
        decide_integration_event(integration.status, IntegrationEvent.REPLACE_CREDENTIALS)
    except lifecycle.InvalidTransition as error:
        refusal = _rejected(ctx, integration, error)
    else:
        return
    raise refusal  # outside the except block: nothing chained


def _stored_set(ctx: TenantContext, integration_id: uuid.UUID) -> _SetSeen | None:
    """The id and version of the integration's set, still sealed; ``None`` if it has none."""
    row = (
        CredentialSet.objects.for_tenant(ctx)
        .filter(integration_id=integration_id)
        .values_list("id", "version")
        .first()
    )
    return None if row is None else _SetSeen(*row)


def _candidate(
    ctx: TenantContext,
    integration: Integration,
    adapter_cls: type[BaseAdapter],
    environment: ProviderEnvironment,
    values: dict[str, CleanValue],
) -> IntegrationContext:
    """The context the adapter tests: the stored integration with the new set, in memory.

    A configuration that can't be carried is ``409 field_data_outdated`` (design.md §12.4).
    """
    with field_data_refused():
        configuration = migrated_configuration(adapter_cls, integration)
    return IntegrationContext(
        integration_id=integration.pk,
        organization_id=ctx.organization_id,
        environment=environment,
        account_id=integration.account_id,
        credentials=writes.candidate_credentials(values),
        configuration=configuration,
    )


def _write(
    ctx: TenantContext,
    integration: Integration,
    decision: Save,
    stored_set: _SetSeen,
    columns: dict[str, Any],
    *,
    now: datetime,
) -> int | None:
    """The state and the new set in a savepoint; the new version, ``None`` if the account is taken.

    The set is one ``UPDATE`` of its row (RN-INT-06), filtered by the id and version read in
    step 2: under the integration's lock nothing else changes it, so it always writes one row. The
    version grows on that same row, never restarts (a report for an older one never applies,
    ``auth_failure``).
    """
    try:
        with transaction.atomic():
            writes.apply_save(integration, decision, now=now)
            integration.save(update_fields=_FIELDS)
            rows = (
                CredentialSet.objects.for_tenant(ctx)
                .filter(pk=stored_set.id, version=stored_set.version)
                .update(**columns, version=F("version") + 1)
            )
            if rows != 1:
                raise RuntimeError("the locked integration's set changed under its lock")
    except IntegrityError as error:
        if writes.refused_constraint(error) != ACCOUNT_RESERVED:
            raise  # any other integrity error is a bug
        return None
    return stored_set.version + 1


def _record(ctx: TenantContext, integration: Integration, version: int, from_status: str) -> None:
    record_event(
        IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REPLACED,
        ctx=ctx,
        metadata={"integration_id": str(integration.pk), "version": version},
    )
    if integration.connection_status != from_status:
        record_event(
            IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED,
            ctx=ctx,
            metadata={
                "integration_id": str(integration.pk),
                **_changed(integration, from_status),
                "operation": OPERATION,
            },
        )


def _changed(integration: Integration, from_status: str) -> dict[str, object]:
    """Ids and closed values only (design.md §3.10, §6.4)."""
    return {
        "from_status": from_status,
        "to_status": integration.connection_status,
        "reason": integration.connection_reason,
        "origin": StatusOrigin.TEST.value,
    }
