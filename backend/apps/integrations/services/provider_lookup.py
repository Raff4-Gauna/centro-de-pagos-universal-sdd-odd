"""What the provider has, read on demand to import it (RN-INT-23, Q-428, design.md §6.1).

``list_provider_stores(ctx, integration_id)``: the Stores of the account, as the adapter lists them.
``list_provider_pos(ctx, link_id)``: the POS of the Store of a link (RN-INT-12), active or not. A
link without a Store has none: the answer is empty and the provider, which would list every POS of
the account, is not called (Q-446 a)).
Who may ask (owner or admin, ``integration.provider_lookup``, ``READ``) is the route's
``ActionPermission``; the organization is always ``ctx``'s. ``_listed`` is the part every list of
the provider shares. In this order:

1. The integration, or the link, belongs to the organization (``404 not_found``, RN-INT-09).
2. Its adapter is in the registry (``409 provider_not_registered``, Q-422 a)) and has the operation
   (``409 capability_not_supported``), before anything is decrypted.
3. ``provider_session`` finds its credential set (``409 integration_without_credentials``: only a
   disconnected one has none; an inactive one may be read, Q-431 b) is only for creating).
4. The provider, in that session: outside any transaction, without a lock. Its errors are
   ``errors.py::provider_refused``; a refusal of the credentials is also marked on the integration.

Nothing the provider answers is stored nor logged.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable

from apps.common.tenancy.context import TenantContext
from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    Operation,
    ProviderPos,
    ProviderRef,
    ProviderStore,
)
from apps.integrations.errors import CapabilityMissing, CredentialsMissing
from apps.integrations.models import Integration
from apps.integrations.selectors.branch_links import get_link
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import get_integration
from apps.integrations.services.provider_gateway import provider_session
from apps.integrations.services.provider_resources import provider_refusals
from apps.integrations.services.resolve_context import IntegrationWithoutCredentials


def list_provider_stores(
    ctx: TenantContext, integration_id: uuid.UUID
) -> tuple[ProviderStore, ...]:
    integration = get_integration(ctx, integration_id)
    _require_pos_management(integration, Operation.LIST_STORES)
    return _listed(ctx, integration, Operation.LIST_STORES, lambda adapter: adapter.list_stores())


def list_provider_pos(ctx: TenantContext, link_id: uuid.UUID) -> tuple[ProviderPos, ...]:
    link = get_link(ctx, link_id)
    integration = get_integration(ctx, link.integration_id)
    _require_pos_management(integration, Operation.LIST_POS)
    if not link.store_ref:
        return ()
    store_ref = ProviderRef(link.store_ref)
    return _listed(ctx, integration, Operation.LIST_POS, lambda each: each.list_pos(store_ref))


def _require_pos_management(integration: Integration, operation: Operation) -> None:
    adapter_cls = registered_adapter(integration, operation=operation.value)
    if Capability.POS_MANAGEMENT not in adapter_cls.capabilities:
        raise CapabilityMissing()


def _listed[Item](
    ctx: TenantContext,
    integration: Integration,
    operation: Operation,
    read: Callable[[BaseAdapter], tuple[Item, ...]],
) -> tuple[Item, ...]:
    with provider_refusals():
        try:
            with provider_session(ctx, integration.pk, operation=operation) as adapter:
                return read(adapter)
        except IntegrationWithoutCredentials:
            raise CredentialsMissing() from None
