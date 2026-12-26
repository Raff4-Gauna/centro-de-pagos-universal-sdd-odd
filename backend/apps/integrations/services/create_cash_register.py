"""Create a cash register ("Caja") (RF-INT-09, RN-INT-12, design.md §4.6; T-INT-39).

Who may call it (owner or admin, ``cash_register.create``) is the route's ``ActionPermission``; the
organization is always ``ctx``'s (RN-INT-09) and ``created_by`` its user. Its other writes, which
never reach the provider, are ``services/cash_registers.py``; what this one shares with the link's
creation, ``services/provider_resources.py``.

``mode`` says where the reference to the provider's point of sale (POS) comes from (Q-411):
``create`` asks the provider for it (``ensure_pos`` under the link's Store, with a stable key made
of the integration, the ``Branch`` and the name: a retry gets the same POS), ``import`` takes one
that ``list_pos`` has for that Store (the provider filters, not the Hub) and ``manual`` the one the
user typed, without reaching the provider. The first two are only for an adapter with
``POS_MANAGEMENT`` and the last one only for one without it (Q-438 a)). The POS gets the name as
``domain/names.py::provider_name`` leaves it; the register and the key keep theirs (Q-437 a)). In
this order:

1. The integration and the ``Branch`` belong to the organization (``404 not_found``, before any
   other answer) and the body is valid: the mode the adapter admits, its reference and the name.
2. The integration, then the ``Branch``, are active (``409 resource_inactive``, Q-431 b)); their
   link exists and is active (``409 branch_link_required``, Q-424); and neither the name among the
   link's active registers nor the informed reference in the integration is taken (``409
   conflict``, Q-413 a)).
3. The provider, in ``provider_session``: outside any transaction, without a lock. Its errors are
   ``errors.py::provider_refused`` and nothing is saved.
4. One transaction: ``ensure_writable`` → integration → ``Branch`` → link (the fixed lock order),
   the three still active, the ``INSERT`` in a savepoint (the constraints decide a race) and
   ``cash_register.created``.

If 4 fails after ``create`` got a POS, the POS stays at the provider and the next try reuses it;
the failure is logged (``integrations.cash_register_not_saved``, design.md §11.1). A renamed or
inactive register keeps its POS, so creating another with the name it was born with gets that same
POS and is ``409 conflict``: the text says so.

Two bodies are ``400 validation_error`` without calling the provider: in ``create``, a name with
nothing left to send is ``name``: ``invalid`` (Q-441 a)); in ``create`` and ``import``, a link
without a Store is ``mode``: ``not_available`` (Q-442 a)), answered after the activity.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum

from django.db import transaction
from django.db.models import QuerySet, Value
from django.db.models.functions import Lower
from rest_framework.exceptions import ErrorDetail, ValidationError

from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait, ensure_writable
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.errors import BranchLinkRequiredReason
from apps.integrations.domain.external_keys import pos_key
from apps.integrations.domain.field_validation import FieldErrorCode
from apps.integrations.domain.names import provider_name
from apps.integrations.engine import EnsurePos, Operation, ProviderRef
from apps.integrations.errors import BranchLinkRequired
from apps.integrations.models import BranchLink, CashRegister, Integration
from apps.integrations.models.cash_register import CashRegisterOrigin
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.selectors.integrations import get_integration, lock_integration
from apps.integrations.services import provider_resources as resources
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.cash_registers import (
    NAME_TAKEN,
    UNIQUE_ACTIVE_NAME,
    CashRegisterConflict,
    clean_name,
)
from apps.integrations.services.provider_gateway import provider_session
from apps.integrations.services.writes import Errors
from apps.tenancy.selectors.branches import get_branch, lock_branch

NOT_SAVED_EVENT = "integrations.cash_register_not_saved"
# ``operation`` of ``integrations.provider_not_registered`` (design.md §3.10).
OPERATION = "create_cash_register"
UNIQUE_PROVIDER_REF = "cash_register_unique_provider_ref"
# Constraint of the database → what the conflict says (design.md §5).
_CONFLICTS = {
    UNIQUE_ACTIVE_NAME: NAME_TAKEN,
    UNIQUE_PROVIDER_REF: (
        "Ese punto de venta del proveedor ya está en otra caja de la integración, aunque esté"
        " inactiva o haya cambiado de nombre."
    ),
}


class RegisterMode(StrEnum):
    """How a new register gets its POS reference (Q-411, design.md §4.6)."""

    CREATE = "create"
    IMPORT = "import"
    MANUAL = "manual"


_ORIGINS = {
    RegisterMode.CREATE: CashRegisterOrigin.CREATED,
    RegisterMode.IMPORT: CashRegisterOrigin.IMPORTED,
    RegisterMode.MANUAL: CashRegisterOrigin.MANUAL,
}


@dataclass(frozen=True, slots=True)
class _Body:
    mode: RegisterMode
    name: str
    provider_ref: str  # empty in ``create``


@audit_trigger(IntegrationsAuditAction.CASH_REGISTER_CREATED)
def create_cash_register(
    ctx: TenantContext,
    *,
    branch_id: uuid.UUID,
    integration_id: uuid.UUID,
    name: object,
    mode: object,
    provider_ref: object = None,
) -> CashRegister:
    created_by_id = resources.creator_id(ctx)
    integration, branch = get_integration(ctx, integration_id), get_branch(ctx, branch_id)
    body = _clean(integration, name, mode, provider_ref)
    resources.require_active(integration, branch)
    link = _require_link(_links(ctx, integration.pk, branch.pk).first())
    _require_store(link, body.mode)
    _require_free(ctx, link, body)

    register = CashRegister(
        organization_id=ctx.organization_id,
        branch=branch,
        integration=integration,
        name=body.name,
        provider_ref=_provider_ref(ctx, link, body),
        origin=_ORIGINS[body.mode].value,
        created_by_id=created_by_id,
    )
    try:
        _insert(ctx, register)
    except Exception as error:
        if body.mode is RegisterMode.CREATE:
            resources.log_not_saved(
                NOT_SAVED_EVENT, integration=integration, branch_id=branch.pk, error=error
            )
        raise
    return register


def _clean(integration: Integration, name: object, mode: object, provider_ref: object) -> _Body:
    errors: Errors = {}
    ref = ""
    known_mode = resources.clean_mode(RegisterMode, mode, "mode", errors)
    if known_mode is not None:
        adapter_cls = registered_adapter(integration, operation=OPERATION)  # Q-422 a)
        by_hand = known_mode is RegisterMode.MANUAL
        if resources.is_admitted(adapter_cls, "mode", errors, by_hand=by_hand):
            wanted = known_mode is not RegisterMode.CREATE
            ref = resources.clean_ref(provider_ref, "provider_ref", errors, wanted=wanted)
    cleaned = ""
    if name is None:
        resources.fail(errors, "name", FieldErrorCode.REQUIRED)
    else:
        cleaned = clean_name(name, errors)
        if known_mode is RegisterMode.CREATE and cleaned and not provider_name(cleaned):
            # No name left to send (Q-441 a)).
            resources.fail(errors, "name", FieldErrorCode.INVALID)
    if errors or known_mode is None:
        raise ValidationError(errors)
    return _Body(mode=known_mode, name=cleaned, provider_ref=ref)


def _links(
    ctx: TenantContext, integration_id: uuid.UUID, branch_id: uuid.UUID
) -> QuerySet[BranchLink]:
    """At most one, in any state (Q-429)."""
    links = BranchLink.objects.for_tenant(ctx)
    return links.filter(integration_id=integration_id, branch_id=branch_id)


def _require_link(link: BranchLink | None) -> BranchLink:
    if link is None:
        raise BranchLinkRequired(BranchLinkRequiredReason.MISSING)
    if not link.is_active:
        raise BranchLinkRequired(BranchLinkRequiredReason.INACTIVE)
    return link


def _require_store(link: BranchLink, mode: RegisterMode) -> None:
    """A link made without a Store has nowhere to put a POS nor to list them from.

    Only one older than the ``POS_MANAGEMENT`` of its adapter can be so (Q-438 a)): the
    mode is not available and the provider is not called (Q-442 a)).
    """
    if mode is not RegisterMode.MANUAL and not link.store_ref:
        message = "El vínculo de esa sucursal no tiene un Store del proveedor."
        raise ValidationError({"mode": [ErrorDetail(message, code=resources.NOT_AVAILABLE)]})


def _require_free(ctx: TenantContext, link: BranchLink, body: _Body) -> None:
    """Nothing is asked to the provider for a register that cannot be saved; the constraints decide.

    The name is compared as ``cash_register_unique_active_name`` compares it.
    """
    registers = CashRegister.objects.for_tenant(ctx).filter(integration_id=link.integration_id)
    named = registers.filter(branch_id=link.branch_id, is_active=True)
    if named.annotate(key=Lower("name")).filter(key=Lower(Value(body.name))).exists():
        raise CashRegisterConflict(_CONFLICTS[UNIQUE_ACTIVE_NAME])
    if body.provider_ref and registers.filter(provider_ref=body.provider_ref).exists():
        raise CashRegisterConflict(_CONFLICTS[UNIQUE_PROVIDER_REF])


def _provider_ref(ctx: TenantContext, link: BranchLink, body: _Body) -> str:
    """The reference of the new register; the provider is called only to create or import."""
    if body.mode is RegisterMode.MANUAL:
        return body.provider_ref
    integration_id, store_ref = link.integration_id, ProviderRef(link.store_ref)
    if body.mode is RegisterMode.CREATE:
        key = pos_key(integration_id, link.branch_id, body.name)
        name = provider_name(body.name)
        request = EnsurePos(external_key=key, store_ref=store_ref, name=name)
        with (
            resources.provider_refusals(),
            provider_session(ctx, integration_id, operation=Operation.ENSURE_POS) as adapter,
        ):
            return adapter.ensure_pos(request).value
    with (
        resources.provider_refusals(),
        provider_session(ctx, integration_id, operation=Operation.LIST_POS) as adapter,
    ):
        listed = {pos.ref.value for pos in adapter.list_pos(store_ref)}
    resources.require_listed(body.provider_ref, listed, "provider_ref")
    return body.provider_ref


def _insert(ctx: TenantContext, register: CashRegister) -> None:
    with transaction.atomic():
        ensure_writable(ctx)
        integration = lock_integration(ctx, register.integration_id)
        branch = lock_branch(ctx, register.branch_id)
        with bounded_lock_wait():
            links = _links(ctx, integration.pk, branch.pk).select_for_update(no_key=True)
            link = links.first()
        resources.require_active(integration, branch)
        _require_link(link)
        refused = resources.save_new(register, _CONFLICTS)
        if refused is None:
            metadata = {"cash_register_id": str(register.pk), "origin": register.origin}
            record_event(IntegrationsAuditAction.CASH_REGISTER_CREATED, ctx=ctx, metadata=metadata)
            return
    # Outside the except block and the transaction: the database message is not chained.
    raise CashRegisterConflict(_CONFLICTS[refused])
