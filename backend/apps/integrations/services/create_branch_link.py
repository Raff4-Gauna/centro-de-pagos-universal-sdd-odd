"""Create a ``Branch`` ↔ integration link (RF-INT-10, RN-INT-23, design.md §4.6; T-INT-37).

Who may call it (owner or admin, ``branch_link.create``) is the route's ``ActionPermission``; the
organization is always ``ctx``'s (RN-INT-09) and ``created_by`` its user. Its other transitions,
which never reach the provider, are ``services/branch_links.py``.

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
stored as JSON: a ``decimal`` value as its text, never a ``float`` (C-02).
"""

from __future__ import annotations

import uuid
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum

from django.db import IntegrityError, transaction
from rest_framework.exceptions import APIException, ErrorDetail, ValidationError

from apps.common.logging import get_logger
from apps.common.tenancy.context import OrgStatus, TenantContext, UserActor
from apps.common.tenancy.errors import OrganizationSuspended
from apps.common.tenancy.locks import ensure_writable
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.errors import ResourceInactiveReason
from apps.integrations.domain.external_keys import store_key
from apps.integrations.domain.field_validation import FIELD_MESSAGES, CleanValue, FieldErrorCode
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.domain.names import provider_name
from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    ContractValueError,
    EnsureStore,
    FieldSection,
    IntegrationError,
    Operation,
    ProviderEnvironment,
    ProviderRef,
    get_registry,
)
from apps.integrations.errors import (
    BranchLinkConflict,
    CapabilityMissing,
    ResourceInactive,
    provider_refused,
)
from apps.integrations.models import BranchLink, Integration
from apps.integrations.models.branch_link import StoreOrigin
from apps.integrations.selectors.integrations import get_integration, lock_integration
from apps.integrations.services import writes
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.provider_gateway import provider_session
from apps.integrations.services.resolve_context import IntegrationWithoutCredentials
from apps.tenancy.models import Branch
from apps.tenancy.selectors.branches import get_branch, lock_branch

NOT_SAVED_EVENT = "integrations.branch_link_not_saved"
# Constraint of the database → what the conflict says (design.md §5).
_CONFLICTS = {
    "branch_link_one_per_pair": BranchLinkConflict.default_detail,
    "branch_link_unique_store_ref": "Esa referencia ya está en otro vínculo de la integración.",
}

_NOT_AVAILABLE = "Con este proveedor la referencia se crea o se importa."

logger = get_logger(__name__)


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
    actor = ctx.actor
    if not isinstance(actor, UserActor):
        raise TypeError("a link is created by a user (created_by)")
    # Before any call to the provider (RN-INT-15); ``ensure_writable`` stays the authority.
    if ctx.organization_status is OrgStatus.SUSPENDED:
        raise OrganizationSuspended
    integration, branch = get_integration(ctx, integration_id), get_branch(ctx, branch_id)
    body = _clean(integration, branch, store_mode, store_ref, {} if data is None else data)
    _require_active(integration, branch)
    _require_free(ctx, integration, branch, body.store_ref)

    link = BranchLink(
        organization_id=ctx.organization_id,
        branch=branch,
        integration=integration,
        store_ref=_store_ref(ctx, integration, branch, body),
        store_origin=_ORIGINS[body.mode].value,
        data=writes.storable(body.data),
        created_by_id=actor.user_id,
    )
    try:
        _insert(ctx, link)
    except Exception as error:
        if body.mode is StoreMode.CREATE:
            logger.warning(
                NOT_SAVED_EVENT,
                integration_id=str(integration.pk),
                branch_id=str(branch.pk),
                provider_code=integration.provider_code,
                reason=error.default_code if isinstance(error, APIException) else "error",
            )
        raise
    return link


def _clean(
    integration: Integration, branch: Branch, mode: object, store_ref: object, data: object
) -> _Body:
    errors: writes.Errors = {}
    adapter_cls = get_registry().get(integration.provider_code)
    known = {member.value: member for member in StoreMode}
    clean_mode = known.get(mode) if isinstance(mode, str) else None
    clean_ref = ""
    if clean_mode is None:
        missing = mode is None or mode == ""
        _fail(errors, "store_mode", FieldErrorCode.REQUIRED if missing else FieldErrorCode.INVALID)
    elif _is_admitted(adapter_cls, clean_mode):
        clean_ref = _clean_ref(clean_mode, store_ref, errors)
        if clean_mode is StoreMode.CREATE and not provider_name(branch.name):
            _fail(errors, "branch_id", FieldErrorCode.INVALID)  # no name left to send
    else:
        errors["store_mode"] = [ErrorDetail(_NOT_AVAILABLE, code="not_available")]
    section = FieldSection.BRANCH_LINK
    environment = ProviderEnvironment(integration.environment)
    values, found = writes.check_section(adapter_cls, section, data, environment=environment)
    # The body calls the section ``data`` (design.md §6.1).
    errors.update({key.replace(section.value, "data", 1): each for key, each in found.items()})
    if errors or clean_mode is None:
        raise ValidationError(errors)
    return _Body(mode=clean_mode, store_ref=clean_ref, data=values)


def _fail(errors: writes.Errors, field: str, code: FieldErrorCode) -> None:
    errors[field] = [ErrorDetail(FIELD_MESSAGES[code], code=code.value)]


def _is_admitted(adapter_cls: type[BaseAdapter], mode: StoreMode) -> bool:
    """With ``POS_MANAGEMENT`` the Store is created or imported; without it, only by hand."""
    manages_stores = Capability.POS_MANAGEMENT in adapter_cls.capabilities
    if mode in (StoreMode.CREATE, StoreMode.IMPORT):
        if not manages_stores:
            raise CapabilityMissing()
        return True
    return not manages_stores


def _clean_ref(mode: StoreMode, value: object, errors: writes.Errors) -> str:
    """The reference ``import`` and ``manual`` need, as the engine accepts one; else none."""
    missing = value is None or value == ""
    if mode in (StoreMode.CREATE, StoreMode.NONE):
        if not missing:
            _fail(errors, "store_ref", FieldErrorCode.UNKNOWN_FIELD)
        return ""
    if missing:
        _fail(errors, "store_ref", FieldErrorCode.REQUIRED)
        return ""
    if isinstance(value, str):
        with suppress(ContractValueError):
            return ProviderRef(value).value
    _fail(errors, "store_ref", FieldErrorCode.INVALID)
    return ""


def _require_active(integration: Integration, branch: Branch) -> None:
    if integration.status != IntegrationStatus.ACTIVE.value:
        raise ResourceInactive(ResourceInactiveReason.INTEGRATION_INACTIVE)
    if not branch.is_active:
        raise ResourceInactive(ResourceInactiveReason.BRANCH_INACTIVE)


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
    try:
        if body.mode is StoreMode.CREATE:
            key = store_key(integration.pk, branch.pk)
            name = provider_name(branch.name)
            request = EnsureStore(external_key=key, name=name, data=body.data)
            with provider_session(ctx, integration.pk, operation=Operation.ENSURE_STORE) as adapter:
                return adapter.ensure_store(request).value
        with provider_session(ctx, integration.pk, operation=Operation.LIST_STORES) as adapter:
            listed = {store.ref.value for store in adapter.list_stores()}
    except IntegrationWithoutCredentials:
        # Disconnected since the check: an active integration always has its set (spec §10).
        raise ResourceInactive(ResourceInactiveReason.INTEGRATION_INACTIVE) from None
    except IntegrationError as error:
        raise provider_refused(error) from error
    if body.store_ref not in listed:
        errors: writes.Errors = {}
        _fail(errors, "store_ref", FieldErrorCode.INVALID)
        raise ValidationError(errors)
    return body.store_ref


def _insert(ctx: TenantContext, link: BranchLink) -> None:
    with transaction.atomic():
        ensure_writable(ctx)
        integration = lock_integration(ctx, link.integration_id)
        _require_active(integration, lock_branch(ctx, link.branch_id))
        refused = _save_new(link)
        if refused is None:
            metadata = {"branch_link_id": str(link.pk), "store_origin": link.store_origin}
            record_event(IntegrationsAuditAction.BRANCH_LINK_CREATED, ctx=ctx, metadata=metadata)
            return
    # Outside the except block and the transaction: the database message is not chained.
    raise BranchLinkConflict(_CONFLICTS[refused])


def _save_new(link: BranchLink) -> str | None:
    """Inserts in a savepoint; the name of the uniqueness constraint that refused it, if any."""
    try:
        with transaction.atomic():
            link.save(force_insert=True)
    except IntegrityError as error:
        refused = writes.refused_constraint(error)
        if refused not in _CONFLICTS:
            raise  # any other integrity error is a bug
        return refused
    return None
