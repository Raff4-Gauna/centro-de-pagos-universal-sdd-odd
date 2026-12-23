"""What each role reads of an integration (RN-INT-04, RN-INT-20, RN-INT-27; design.md §6.5).

``integration_views(ctx, integrations)`` builds the ``Integration`` of §6.5 for each one:

- the **summary**, for every role: ``{id, name, provider_code, provider_display_name, environment,
  status, connection_status, capabilities[], provider_available, allowed_actions[]}``;
- plus ``management``, only when the actor may ``integration.read_detail`` (owner and admin, also
  with the organization suspended: it is a ``READ``). For ``operator`` and ``viewer`` the key does
  not exist (AC-INT-30): no credential nor configuration field, no account id, no webhook route
  key, no "configured" mark.

``management.credentials`` is ``{public_fields{}, secret_fields: [{name, configured: true}],
updated_at}`` or ``null`` without a set (a disconnected integration, RN-INT-24): of a secret field
only that it is configured and the date of the last update, never its value nor any part of it
(RN-INT-04, Q-405). It comes from ``selectors/integrations.py::credential_summaries``, which never
reads the ciphertext. One query for the sets of the whole page, and none for a summary.

``management.configuration`` and ``management.credentials.public_fields`` come carried to the
adapter's current schema version (``domain/field_data.py::current_section``, RN-INT-28, design.md
§12.3), in memory: reading never writes. A section that can't be carried logs
``integrations.field_data_outdated`` (ERROR, ``operation=read_detail``) and shows only the fields
the current schema declares non-secret (``declared_only``), still ``200`` (AC-INT-49). Out of the
registry there is no schema: the stored data is shown as it is (Q-422 a)).

The provider is read from the engine's registry (``get_registry().get()``, SPEC-03 RF-ENG-01), by
its class attributes: nothing is instantiated, decrypted nor called. Q-422 a): an integration of a
provider out of the registry or with its flag off stays visible and ``provider_available`` is
``false`` (``selectors/catalog.py::enabled_provider``). Out of the registry its capabilities are
unknown (``[]``) and its display name falls back to its ``provider_code``.

``allowed_actions`` are the actions on that integration that the matrix lets through now
(``authz.checks.allowed_actions``: role and suspension, RN-INT-08, RN-INT-15) *and* that its
activity status admits (spec §10, ``domain/lifecycle.py::decide_integration_event``):
``integration.update`` and ``integration.regenerate_webhook_key`` in every status (design.md §6.1
restricts neither by status), plus the lifecycle and credential actions the state machine accepts.
Reactivating a disconnected one is offered: it needs a new credential set, which the route asks for.

``management.disconnect_blocked_reason`` (design.md §6.5, RN-INT-24) is ``"pending_charges"`` while
the charges module (``services/ports.py::PendingChargesPort``) reports ``pending`` charges of an
integration that could otherwise be disconnected, and ``null`` otherwise (a disconnected one is
never "blocked": it cannot be disconnected again). The UI disables "Desconectar" with it; the
route still decides under its lock (design.md §4.5), so this is a hint read now, not a promise. The
port is asked only to build ``management`` (owner and admin), once per integration of the page.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from apps.common.authz.checks import allowed_actions
from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.field_data import FieldDataOutdated, declared_only
from apps.integrations.domain.lifecycle import (
    CredentialsRequired,
    IntegrationEvent,
    InvalidTransition,
    decide_integration_event,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.engine import (
    BaseAdapter,
    FieldSection,
    ProviderNotRegistered,
    StoredValue,
    get_registry,
)
from apps.integrations.models import Integration
from apps.integrations.selectors.catalog import enabled_provider
from apps.integrations.selectors.integrations import CredentialSummary, credential_summaries
from apps.integrations.services.integration_lifecycle import PendingCharges
from apps.integrations.services.ports import get_pending_charges_port
from apps.integrations.services.resolve_context import READ_DETAIL, current_or_log

_A = IntegrationsAction
_E = IntegrationEvent
_READ_DETAIL = INTEGRATIONS_ACTIONS[_A.INTEGRATION_READ_DETAIL]
DISCONNECT_BLOCKED_BY_PENDING_CHARGES: str = PendingCharges.default_code
# In the order the UI offers them; each lifecycle action with the event that decides it.
_ACTIONS: tuple[tuple[IntegrationsAction, IntegrationEvent | None], ...] = (
    (_A.INTEGRATION_UPDATE, None),
    (_A.INTEGRATION_REPLACE_CREDENTIALS, _E.REPLACE_CREDENTIALS),
    (_A.INTEGRATION_TEST_CONNECTION, _E.TEST_CONNECTION),
    (_A.INTEGRATION_DEACTIVATE, _E.DEACTIVATE),
    (_A.INTEGRATION_REACTIVATE, _E.REACTIVATE),
    (_A.INTEGRATION_DISCONNECT, _E.DISCONNECT),
    (_A.INTEGRATION_REGENERATE_WEBHOOK_KEY, None),
)


def may_read_detail(ctx: TenantContext) -> bool:
    """Whether the actor gets ``management`` (``integration.read_detail``, owner and admin)."""
    return bool(allowed_actions(ctx, [_READ_DETAIL]))


def _admits(status: str, event: IntegrationEvent | None) -> bool:
    if event is None:
        return True
    try:
        decide_integration_event(status, event)
    except CredentialsRequired:  # a disconnected one comes back with a new set
        return True
    except InvalidTransition:
        return False
    return True


def _allowed(ctx: TenantContext, integration: Integration) -> list[str]:
    admitted = [action for action, event in _ACTIONS if _admits(integration.status, event)]
    return allowed_actions(ctx, [INTEGRATIONS_ACTIONS[action] for action in admitted])


def _adapter_class(provider_code: str) -> type[BaseAdapter] | None:
    try:
        return get_registry().get(provider_code)
    except ProviderNotRegistered:
        return None


def _provider(provider_code: str) -> dict[str, Any]:
    adapter_cls = _adapter_class(provider_code)
    if adapter_cls is None:
        return {
            "provider_display_name": provider_code,
            "capabilities": [],
            "provider_available": False,
        }
    return {
        "provider_display_name": adapter_cls.display_name,
        "capabilities": sorted(capability.value for capability in adapter_cls.capabilities),
        "provider_available": enabled_provider(provider_code) is not None,
    }


def _shown(
    integration: Integration,
    section: FieldSection,
    values: Mapping[str, StoredValue],
    *,
    stored_version: int,
    secret_names: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """A stored section as the detail shows it (design.md §12.3)."""
    adapter_cls = _adapter_class(integration.provider_code)
    if adapter_cls is None:
        return dict(values)
    try:
        return current_or_log(
            adapter_cls,
            section,
            values,
            stored_version=stored_version,
            secret_names=secret_names,
            integration=integration,
            operation=READ_DETAIL,
        )
    except FieldDataOutdated:
        return declared_only(adapter_cls, section, values)


def _credentials(
    integration: Integration, summary: CredentialSummary | None
) -> dict[str, Any] | None:
    if summary is None:
        return None
    public = _shown(
        integration,
        FieldSection.CREDENTIALS,
        summary.public_fields,
        stored_version=summary.field_schema_version,
        secret_names=frozenset(summary.secret_field_names),
    )
    return {
        "public_fields": public,
        "secret_fields": [
            {"name": name, "configured": True} for name in summary.secret_field_names
        ],
        "updated_at": summary.updated_at,
    }


def _disconnect_blocked_reason(ctx: TenantContext, integration: Integration) -> str | None:
    if not _admits(integration.status, _E.DISCONNECT):
        return None
    pending = get_pending_charges_port().has_pending_charges(ctx, integration.pk)
    return DISCONNECT_BLOCKED_BY_PENDING_CHARGES if pending is True else None


def _management(
    ctx: TenantContext, integration: Integration, summary: CredentialSummary | None
) -> dict[str, Any]:
    return {
        "connection_reason": integration.connection_reason,
        "connection_checked_at": integration.connection_checked_at,
        "account_id": integration.account_id,
        "account_unconfirmed": integration.account_unconfirmed,
        "configuration": _shown(
            integration,
            FieldSection.CONFIGURATION,
            integration.configuration,
            stored_version=integration.field_schema_version,
        ),
        "credentials": _credentials(integration, summary),
        "webhook_route_key": integration.webhook_route_key,
        "disconnect_blocked_reason": _disconnect_blocked_reason(ctx, integration),
        "created_at": integration.created_at,
        "created_by_id": integration.created_by_id,
        "deactivated_at": integration.deactivated_at,
        "disconnected_at": integration.disconnected_at,
    }


def _summary(ctx: TenantContext, integration: Integration) -> dict[str, Any]:
    return {
        "id": integration.id,
        "name": integration.name,
        "provider_code": integration.provider_code,
        "environment": integration.environment,
        "status": integration.status,
        "connection_status": integration.connection_status,
        **_provider(integration.provider_code),
        "allowed_actions": _allowed(ctx, integration),
    }


def integration_views(
    ctx: TenantContext, integrations: Iterable[Integration]
) -> list[dict[str, Any]]:
    """The representation of each integration, as the actor of ``ctx`` may read it."""
    rows: Sequence[Integration] = list(integrations)
    views = [_summary(ctx, integration) for integration in rows]
    if not may_read_detail(ctx):
        return views
    summaries = credential_summaries(ctx, [integration.pk for integration in rows])
    for view, integration in zip(views, rows, strict=True):
        view["management"] = _management(ctx, integration, summaries.get(integration.pk))
    return views
