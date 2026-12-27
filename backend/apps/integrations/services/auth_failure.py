"""A ``ProviderAuthError`` in a real operation (RF-INT-13, RN-INT-21, Q-409, design.md §4.7).

``report_provider_auth_error(ctx, integration_id, *, credential_set_id, version, reason,
operation)`` is what ``provider_session`` calls when the provider refused the credentials of an
operation over a charge or a Store (SPEC-05/06/07); never a connection test, which has its own
outcome (§4.2, §4.4).

In its own transaction it locks the integration (``selectors/integrations.py::lock_integration``;
one of another organization is ``404 not_found``) and reads the id and version of its credential
set. Only if both are still the ones the session decrypted, the report applies: after a replacement
(``version + 1`` on the same row), a disconnection (no set) or a later reactivation (another row, at
version 1 again: only the id tells it apart, §4.3), the set the provider refused is not the current
one, whose state is not overwritten. Applied to an integration that was not ``credentials_invalid``
yet, it writes that status with ``auth_invalid``, the reason a connection test stores for refused
credentials (H-4), and the check date, and emits ``integration.connection_status_changed``
(``reason=auth_invalid``, ``origin=real_operation``, ``operation``) with the ``SYSTEM`` actor
``provider_auth_error``. One already invalid keeps its state and nothing is emitted. It does not
call ``ensure_writable``: like the ``SystemActor`` changes, it is the system's, not a request of the
organization (RN-INT-15).

There is no renewal nor retry in the MVP (Q-409): the caller re-raises the error. Logs (after the
transaction): ``integrations.provider_auth_failure`` (``applied``, and the engine's ``reason``, only
for diagnosis) and, when the status changed, ``integrations.connection_status_changed`` (design.md
§3.10). Neither carries a credential value; the engine's ``reason`` is one of its closed list
(C-06).
"""

from __future__ import annotations

import uuid
from enum import StrEnum

from django.db import transaction
from django.utils import timezone

from apps.common.audit.port import AuditActor, AuditActorKind
from apps.common.logging import get_logger
from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.connection import IntegrationConnectionStatus
from apps.integrations.domain.errors import ConnectionTestFailedReason
from apps.integrations.engine import ErrorReason, Operation
from apps.integrations.models import CredentialSet
from apps.integrations.selectors.integrations import lock_integration
from apps.integrations.services.audit import audit_trigger, record_event

PROVIDER_AUTH_FAILURE_EVENT = "integrations.provider_auth_failure"
CONNECTION_STATUS_CHANGED_EVENT = "integrations.connection_status_changed"
ACTOR = AuditActor(kind=AuditActorKind.SYSTEM, name="provider_auth_error")
_INVALID = IntegrationConnectionStatus.CREDENTIALS_INVALID
# What a connection test stores for refused credentials, whoever finds them (H-4, design.md §4.7).
_AUTH_INVALID = ConnectionTestFailedReason.AUTH_INVALID.value
_FIELDS = ["connection_status", "connection_reason", "connection_checked_at", "updated_at"]

logger = get_logger(__name__)


class StatusOrigin(StrEnum):
    """``origin`` of a connection status change (design.md §3.10, §6.4)."""

    TEST = "test"
    REAL_OPERATION = "real_operation"


@audit_trigger(IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED)
def report_provider_auth_error(
    ctx: TenantContext,
    integration_id: uuid.UUID,
    *,
    credential_set_id: uuid.UUID | None,
    version: int | None,
    reason: ErrorReason,
    operation: Operation,
) -> bool:
    """Whether it applied: the set was still that one, at ``version`` (no set never applies)."""
    from_status: str | None = None
    with transaction.atomic():
        integration = lock_integration(ctx, integration_id)
        current = (
            CredentialSet.objects.for_tenant(ctx)
            .filter(integration_id=integration.pk)
            .values_list("pk", "version")
            .first()
        )
        applied = current is not None and current == (credential_set_id, version)
        if applied and integration.connection_status != _INVALID.value:
            from_status = integration.connection_status
            integration.connection_status = _INVALID.value
            integration.connection_reason = _AUTH_INVALID
            integration.connection_checked_at = timezone.now()
            integration.save(update_fields=_FIELDS)
            record_event(
                IntegrationsAuditAction.INTEGRATION_CONNECTION_STATUS_CHANGED,
                ctx=ctx,
                actor=ACTOR,
                metadata={
                    "integration_id": str(integration.pk),
                    "from_status": from_status,
                    "to_status": _INVALID.value,
                    "reason": _AUTH_INVALID,
                    "origin": StatusOrigin.REAL_OPERATION.value,
                    "operation": operation.value,
                },
            )
    log = logger.bind(integration_id=str(integration.pk), provider_code=integration.provider_code)
    log.warning(
        PROVIDER_AUTH_FAILURE_EVENT, operation=operation.value, applied=applied, reason=reason.value
    )
    if from_status is not None:
        log.info(
            CONNECTION_STATUS_CHANGED_EVENT,
            from_status=from_status,
            to_status=_INVALID.value,
            reason=_AUTH_INVALID,
            origin=StatusOrigin.REAL_OPERATION.value,
        )
    return applied
