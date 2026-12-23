"""Catalog of SPEC-04's audit events (RNF-INT-03, RN-INT-17, design.md §6.4). Pure: no Django.

Exactly the list of RNF-INT-03 with the names ``design.md §6.4`` fixes. Every event names the
affected ``integration_id``, ``cash_register_id`` or ``branch_link_id`` in its ``metadata``, except
``integration.credentials_reencrypted``, one event per organization (Q-418), and
``integration.field_data_migrated``, one per organization and provider (RF-INT-16); the actor of
both is the platform operator. No event carries a credential value, ciphertext, nonce, key, nor
the webhook route key (C-06, C-08, RNF-INT-01). Each connection test is not audited, only the
status changes (Q-419 a)).
"""

from __future__ import annotations

from enum import StrEnum


class IntegrationsAuditAction(StrEnum):
    INTEGRATION_CREATED = "integration.created"
    # changed_fields: the names, never the values.
    INTEGRATION_UPDATED = "integration.updated"
    INTEGRATION_CREDENTIALS_REPLACED = "integration.credentials_replaced"
    INTEGRATION_DEACTIVATED = "integration.deactivated"
    INTEGRATION_REACTIVATED = "integration.reactivated"
    INTEGRATION_DISCONNECTED = "integration.disconnected"
    # from_status, to_status, reason, origin (test or real operation), operation (Q-409).
    INTEGRATION_CONNECTION_STATUS_CHANGED = "integration.connection_status_changed"
    INTEGRATION_WEBHOOK_KEY_REGENERATED = "integration.webhook_key_regenerated"
    # Per organization: count, from_key_ids, to_key_id (Q-418).
    INTEGRATION_CREDENTIALS_REENCRYPTED = "integration.credentials_reencrypted"
    # Per organization and provider: provider_code, count, from_versions, to_version (RF-INT-16).
    INTEGRATION_FIELD_DATA_MIGRATED = "integration.field_data_migrated"
    CASH_REGISTER_CREATED = "cash_register.created"
    CASH_REGISTER_UPDATED = "cash_register.updated"
    CASH_REGISTER_DEACTIVATED = "cash_register.deactivated"
    CASH_REGISTER_REACTIVATED = "cash_register.reactivated"
    BRANCH_LINK_CREATED = "branch_link.created"
    BRANCH_LINK_DEACTIVATED = "branch_link.deactivated"
    BRANCH_LINK_REACTIVATED = "branch_link.reactivated"
    # entity, entity_id, status, event (C-05).
    TRANSITION_REJECTED = "transition.rejected"


# The ids an event may name as the affected entity (design.md §6.4).
ENTITY_KEYS = frozenset({"integration_id", "cash_register_id", "branch_link_id"})
# The events of an organization rather than of an entity (Q-418, RF-INT-16).
ORGANIZATION_EVENTS = frozenset(
    {
        IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REENCRYPTED,
        IntegrationsAuditAction.INTEGRATION_FIELD_DATA_MIGRATED,
    }
)
