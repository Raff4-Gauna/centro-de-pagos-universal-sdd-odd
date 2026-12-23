"""The integrations of the active organization (RF-INT-03, RN-INT-09, RN-INT-13, design.md §3.3).

Every read goes through ``Integration.objects.for_tenant(ctx)``: an integration of another
organization is never found nor listed.

- ``get_integration(ctx, integration_id)``: one integration in any state, or ``404 not_found`` with
  the same body for one of another organization and one that does not exist (RN-INT-09). It is also
  how the services of links and registers check that an integration they use belongs to the
  organization (RN-INT-13).
- ``lock_integration(ctx, integration_id)``: the same row ``FOR NO KEY UPDATE`` (its key never
  changes, and the composite foreign keys of the credential set and the link point at it), for the
  lifecycle services: two changes of one integration run one after the other. It waits at most the
  platform's lock timeout (``bounded_lock_wait``), inside the caller's transaction, after
  ``ensure_writable`` has locked the organization (lock order of design.md §4.6).
- ``list_integrations(ctx, status=None)``: every integration of the organization, or only those
  of one activity status (``?status``, design.md §6.1), oldest first.
- ``credential_summaries(ctx, integration_ids)``: of each integration that has a credential set,
  what the detail may show of it (RN-INT-04, Q-405): its public fields, the names of its configured
  secret fields, the date of its last update and the schema version of its public fields
  (RN-INT-28). The query never selects ``ciphertext`` nor ``key_id``: no secret, not even
  encrypted, reaches the API layer. The integration's own version (of ``configuration``) is its
  ``field_schema_version`` column, read with the row.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.db.models import QuerySet

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, require_transaction
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.errors import integration_not_found
from apps.integrations.models import CredentialSet, Integration


@dataclass(frozen=True, slots=True)
class CredentialSummary:
    """What may be shown of a credential set: no secret value, no ciphertext (RN-INT-04)."""

    public_fields: Mapping[str, Any]
    secret_field_names: tuple[str, ...]
    updated_at: datetime
    field_schema_version: int  # of ``public_fields`` (RN-INT-28)


def get_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    integration = Integration.objects.for_tenant(ctx).filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    return integration


def lock_integration(ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    require_transaction("lock_integration")
    with bounded_lock_wait():
        integrations = Integration.objects.for_tenant(ctx).select_for_update(no_key=True)
        integration = integrations.filter(pk=integration_id).first()
    if integration is None:
        raise integration_not_found()
    return integration


def list_integrations(
    ctx: TenantContext, *, status: IntegrationStatus | None = None
) -> QuerySet[Integration]:
    integrations = Integration.objects.for_tenant(ctx)
    if status is not None:
        integrations = integrations.filter(status=status.value)
    return integrations.order_by("created_at", "id")


def credential_summaries(
    ctx: TenantContext, integration_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, CredentialSummary]:
    if not integration_ids:
        return {}
    rows = (
        CredentialSet.objects.for_tenant(ctx)
        .filter(integration_id__in=list(integration_ids))
        .values_list(
            "integration_id",
            "public_fields",
            "secret_field_names",
            "credentials_updated_at",
            "field_schema_version",
        )
    )
    return {
        integration_id: CredentialSummary(
            public_fields=dict(public_fields),
            secret_field_names=tuple(sorted(secret_field_names)),
            updated_at=updated_at,
            field_schema_version=version,
        )
        for integration_id, public_fields, secret_field_names, updated_at, version in rows
    }
