"""The stored credential set of one integration, to resolve its context (RF-INT-08, design.md §4.8).

``stored_credentials(ctx, integration_id)``: the integration and its set in one query
(``CredentialSet.objects.for_tenant(ctx)`` with ``select_related``); only when there is no set,
a second ``for_tenant`` read tells a disconnected integration (no set, RN-INT-24) from one that is
not of the organization. An integration of another organization, or one that does not exist, is
the same ``404 not_found`` (RN-INT-09), before anything is decrypted (AC-INT-16).

It reads in any state of the integration and of the organization: neither the suspension nor the
deactivation stops the system processes over existing charges (RN-INT-15). ``credential_set_id`` and
``version`` come in the same row as the set: they are that set's, and the integration is as it was
then (design.md §4.7). It decrypts nothing: the set comes back sealed, as
``credential_cipher.Sealed``, whose ``repr`` never shows the blob (C-06). Here, and only here
besides the re-encryption, ``ciphertext`` leaves the database. With the set come the names of its
secret fields and the schema version of its ``public_fields`` (RN-INT-28, design.md §12.3): what the
resolution needs to carry the section to the current version without decrypting anything.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.credential_cipher import Sealed
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.selectors.integrations import get_integration


@dataclass(frozen=True, slots=True)
class StoredCredentials:
    """An integration and its sealed set; ``sealed`` is ``None`` when it has none (disconnected)."""

    integration: Integration
    sealed: Sealed | None
    credential_set_id: uuid.UUID | None  # of the sealed set, as ``version``: ``None`` without one
    version: int | None
    public_fields: Mapping[str, Any] = field(repr=False)
    secret_field_names: frozenset[str] = field(default=frozenset(), repr=False)
    field_schema_version: int = 1  # of ``public_fields`` (without a set there is none to carry)


def stored_credentials(ctx: TenantContext, integration_id: uuid.UUID) -> StoredCredentials:
    row = (
        CredentialSet.objects.for_tenant(ctx)
        .select_related("integration")
        .filter(integration_id=integration_id)
        .first()
    )
    if row is None:
        return StoredCredentials(
            integration=get_integration(ctx, integration_id),
            sealed=None,
            credential_set_id=None,
            version=None,
            public_fields={},
        )
    sealed = Sealed(
        key_id=row.key_id, format_version=row.format_version, blob=bytes(row.ciphertext)
    )
    integration: Integration = row.integration
    return StoredCredentials(
        integration=integration,
        sealed=sealed,
        credential_set_id=row.pk,
        version=row.version,
        public_fields=dict(row.public_fields),
        secret_field_names=frozenset(row.secret_field_names),
        field_schema_version=row.field_schema_version,
    )
