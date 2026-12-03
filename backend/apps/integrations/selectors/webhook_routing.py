"""Which integration a webhook route key names, for SPEC-07 (RN-INT-27, RF-INT-14, design.md §5.2).

``find_by_webhook_route_key(key)`` runs before the tenant is known: the webhook route of SPEC-07
reads the key from its URL and asks which organization and integration it belongs to. It is one row
by equality through ``Integration.objects.by_webhook_route_key``, a read-only model scope that the
architecture test allows in this file only (``allowlists.RESTRICTED_SCOPE_ALLOWLIST``), and only
``(organization_id, integration_id)`` comes out: nothing else of the row crosses organizations.

It does not look at the status of the integration nor of the organization: what to answer for one
that is inactive, disconnected or suspended is SPEC-07's (spec §12; RN-INT-15). The key is not a
credential (the signature authenticates the webhook, ``C-07``) but it never reaches a log, an
exception or a ``repr`` (``C-16``, Q-041). With RLS this read needs the same bypass policy as the
tenant resolution (ADR-0001 §8 c)).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from apps.integrations.models import Integration


@dataclass(frozen=True, slots=True)
class RoutedIntegration:
    organization_id: uuid.UUID
    integration_id: uuid.UUID


def find_by_webhook_route_key(key: str) -> RoutedIntegration | None:
    row = Integration.objects.by_webhook_route_key(key).values_list("organization_id", "id").first()
    if row is None:
        return None
    organization_id, integration_id = row
    return RoutedIntegration(organization_id=organization_id, integration_id=integration_id)
