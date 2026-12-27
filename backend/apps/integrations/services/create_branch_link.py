"""Create a ``Branch`` ↔ integration link (RF-INT-10, RN-INT-23, design.md §4.6; T-INT-37).

Who may call it (owner or admin, ``branch_link.create``) is the route's ``ActionPermission``; the
organization is always ``ctx``'s (RN-INT-09) and ``created_by`` its user. Its other transitions,
which never reach the provider, are ``services/branch_links.py``; what this one shares with the
register's creation, ``services/provider_resources.py``.

``store_mode`` says where the Store reference comes from (Q-424): ``create`` asks the provider for
it (``ensure_store`` with a stable key: a retry gets the same Store), ``import`` takes one that
``list_stores`` has (Q-428), ``manual`` the one the user typed and ``none`` leaves it empty. The
last two never reach the provider and are only for an adapter without ``POS_MANAGEMENT``, as the
first two are only for one with it (Q-438 a)). The Store gets the name of the ``Branch`` as
``domain/names.py::provider_name`` leaves it (Q-437 a)). In this order:

1. Both belong to the organization (``404 not_found``, before any other answer) and the body is
   valid: the mode the adapter admits, its reference, a name to send, and the data against
   the adapter's schema (``services/writes.py``, keyed ``data.<field>``).
2. The integration, then the ``Branch``, are active (``409 resource_inactive``, Q-431 b)), and
   neither the pair (Q-429) nor the informed reference (Q-432 a)) is linked yet (``409 conflict``).
3. The provider, in ``provider_session``: outside any transaction, without a lock. Its errors are
   ``errors.py::provider_refused`` and nothing is saved.
4. One transaction: ``ensure_writable`` → integration → ``Branch`` (the fixed lock order), both
   still active, the ``INSERT`` in a savepoint (the constraints decide a race) and
   ``branch_link.created``.

If 4 fails after ``create`` got a Store, the Store stays at the provider and the next try reuses
it; the failure is logged (``integrations.branch_link_not_saved``, design.md §11.1). ``data`` is
stored as JSON: a ``decimal`` value as its text, never a ``float`` (C-02), with the adapter's
current schema version (RN-INT-28, design.md §12.8).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.external_keys import store_key
from apps.integrations.domain.field_validation import CleanValue, FieldErrorCode
from apps.integrations.domain.names import provider_name
from apps.integrations.engine import (
    EnsureStore,
    FieldSection,
    Operation,
    ProviderEnvironment,
)
from apps.integrations.errors import BranchLinkConflict
from apps.integrations.models import BranchLink, Integration
from apps.integrations.models.branch_link import StoreOrigin
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import get_integration, lock_integration
from apps.integrations.services import provider_resources as resources
from apps.integrations.services import writes
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.provider_gateway import provider_session
from apps.tenancy.models import Branch
from apps.tenancy.selectors.branches import get_branch, lock_branch

NOT_SAVED_EVENT = "integrations.branch_link_not_saved"
# ``operation`` of ``integrations.provider_not_registered`` (design.md §3.10).
OPERATION = "create_branch_link"
# Constraint of the database → what the conflict says (design.md §5).
_CONFLICTS = {
    "branch_link_one_per_pair": BranchLinkConflict.default_detail,
    "branch_link_unique_store_ref": "Esa referencia ya está en otro vínculo de la integración.",
}


class StoreMode(StrEnum):
    """How a new link gets its Store reference (Q-424, design.md §4.6)."""

    CREATE = "create"
    IMPORT = "import"
    MANUAL = "manual"
    NONE = "none"


_ORIGINS = {
    StoreMode.CREATE: StoreOrigin.CREATED,
    StoreMode.IMPORT: StoreOrigin.IMPORTED,
    StoreMode.MANUAL: StoreOrigin.MANUAL,
    StoreMode.NONE: StoreOrigin.NONE,
}


@dataclass(frozen=True, slots=True)
class _Body:
    mode: StoreMode
    store_ref: str  # empty in ``create`` and ``none``
    data: dict[str, CleanValue]
    version: int  # the adapter's schema version ``data`` was checked against


@audit_trigger(IntegrationsAuditAction.BRANCH_LINK_CREATED)
def create_branch_link(
    ctx: TenantContext,
    *,
    branch_id: uuid.UUID,
    integration_id: uuid.UUID,
    store_mode: object,
    store_ref: object = None,
    data: object = None,
) -> BranchLink:
    created_by_id = resources.creator_id(ctx)
    integration, branch = get_integration(ctx, integration_id), get_branch(ctx, branch_id)
    body = _clean(integration, branch, store_mode, store_ref, {} if data is None else data)
    resources.require_active(integration, branch)
    _require_free(ctx, integration, branch, body.store_ref)

    link = BranchLink(
        organization_id=ctx.organization_id,
        branch=branch,
        integration=integration,
        store_ref=_store_ref(ctx, integration, branch, body),
        store_origin=_ORIGINS[body.mode].value,
        data=writes.storable(body.data),
        field_schema_version=body.version,
        created_by_id=created_by_id,
    )
    try:
        _insert(ctx, link)
    except Exception as error:
        if body.mode is StoreMode.CREATE:
            resources.log_not_saved(
                NOT_SAVED_EVENT, integration=integration, branch_id=branch.pk, error=error
            )
        raise
    return link


def _clean(
    integration: Integration, branch: Branch, mode: object, store_ref: object, data: object
) -> _Body:
    errors: writes.Errors = {}
    adapter_cls = registered_adapter(integration, operation=OPERATION)  # every mode, Q-422 a)
    ref = ""
    known_mode = resources.clean_mode(StoreMode, mode, "store_mode", errors)
    if known_mode is not None:
        by_hand = known_mode in (StoreMode.MANUAL, StoreMode.NONE)
        if resources.is_admitted(adapter_cls, "store_mode", errors, by_hand=by_hand):
            wanted = known_mode in (StoreMode.IMPORT, StoreMode.MANUAL)
            ref = resources.clean_ref(store_ref, "store_ref", errors, wanted=wanted)
            if known_mode is StoreMode.CREATE and not provider_name(branch.name):
                # No name left to send (Q-441 a)).
                resources.fail(errors, "branch_id", FieldErrorCode.INVALID)
    section = FieldSection.BRANCH_LINK
    environment = ProviderEnvironment(integration.environment)
    values, found = writes.check_section(
        adapter_cls, section, data, environment=environment, name_unknown=True
    )
    # The body calls the section ``data`` (design.md §6.1).
    errors.update({key.replace(section.value, "data", 1): each for key, each in found.items()})
    if errors or known_mode is None:
        raise ValidationError(errors)
    return _Body(
        mode=known_mode, store_ref=ref, data=values, version=adapter_cls.field_schema.version
    )


def _require_free(
    ctx: TenantContext, integration: Integration, branch: Branch, store_ref: str
) -> None:
    """Nothing is asked to the provider for a link that cannot be saved; the constraints decide."""
    links = BranchLink.objects.for_tenant(ctx).filter(integration=integration)
    if links.filter(branch=branch).exists():
        raise BranchLinkConflict(_CONFLICTS["branch_link_one_per_pair"])
    if store_ref and links.filter(store_ref=store_ref).exists():
        raise BranchLinkConflict(_CONFLICTS["branch_link_unique_store_ref"])


def _store_ref(ctx: TenantContext, integration: Integration, branch: Branch, body: _Body) -> str:
    """The reference of the new link; the provider is called only to create or import."""
    if body.mode in (StoreMode.MANUAL, StoreMode.NONE):
        return body.store_ref
    if body.mode is StoreMode.CREATE:
        key = store_key(integration.pk, branch.pk)
        name = provider_name(branch.name)
        request = EnsureStore(external_key=key, name=name, data=body.data)
        with (
            resources.provider_refusals(),
            provider_session(ctx, integration.pk, operation=Operation.ENSURE_STORE) as adapter,
        ):
            return adapter.ensure_store(request).value
    with (
        resources.provider_refusals(),
        provider_session(ctx, integration.pk, operation=Operation.LIST_STORES) as adapter,
    ):
        listed = {store.ref.value for store in adapter.list_stores()}
    resources.require_listed(body.store_ref, listed, "store_ref")
    return body.store_ref


def _insert(ctx: TenantContext, link: BranchLink) -> None:
    with transaction.atomic():
        ensure_writable(ctx)
        integration = lock_integration(ctx, link.integration_id)
        resources.require_active(integration, lock_branch(ctx, link.branch_id))
        refused = resources.save_new(link, _CONFLICTS)
        if refused is None:
            metadata = {"branch_link_id": str(link.pk), "store_origin": link.store_origin}
            record_event(IntegrationsAuditAction.BRANCH_LINK_CREATED, ctx=ctx, metadata=metadata)
            return
    # Outside the except block and the transaction: the database message is not chained.
    raise BranchLinkConflict(_CONFLICTS[refused])
