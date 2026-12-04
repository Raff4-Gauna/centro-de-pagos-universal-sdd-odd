"""The cash registers ("Cajas") of the active organization (RF-INT-09, RN-INT-09, design.md §6.1).

Every read goes through ``CashRegister.objects.for_tenant(ctx)``: a register of another
organization is never found nor listed (AC-INT-20).

Each register comes with what "usable for a new charge" needs (RN-INT-26,
``selectors/usability.py``) in the same query: its ``Branch`` and its integration
(``select_related``) and whether the link of that ``Branch`` with that integration is active (the
``link_is_active`` annotation, an ``EXISTS`` over the organization's links). A listing never asks
once per row.

- ``list_cash_registers(ctx, branch_id=, integration_id=, is_active=)``: every register of the
  organization, active or not, or only those of one ``Branch``, one integration or one state. A
  filter that names a ``Branch`` or an integration of another organization is the ``404 not_found``
  of one that does not exist (design.md §6.1), never an empty page: it goes through ``get_branch``
  and ``get_integration``. Ordered by creation, then id, so a page never repeats or skips one.
- ``get_cash_register(ctx, cash_register_id)``: one register, active or not, or ``404 not_found``
  with the same body for one of another organization and one that does not exist (RN-INT-09).
"""

from __future__ import annotations

import uuid

from django.db.models import Exists, OuterRef, QuerySet
from rest_framework.exceptions import NotFound

from apps.common.tenancy.context import TenantContext
from apps.integrations.models import BranchLink, CashRegister
from apps.integrations.selectors.integrations import get_integration
from apps.tenancy.selectors.branches import get_branch

CASH_REGISTER_NOT_FOUND = "La caja no existe."
# The annotation every register of this module carries; read by ``selectors/usability.py``.
LINK_IS_ACTIVE = "link_is_active"


def _registers(ctx: TenantContext) -> QuerySet[CashRegister]:
    active_link = BranchLink.objects.for_tenant(ctx).filter(
        branch=OuterRef("branch"), integration=OuterRef("integration"), is_active=True
    )
    registers = CashRegister.objects.for_tenant(ctx).select_related("branch", "integration")
    return registers.annotate(**{LINK_IS_ACTIVE: Exists(active_link)})


def list_cash_registers(
    ctx: TenantContext,
    *,
    branch_id: uuid.UUID | None = None,
    integration_id: uuid.UUID | None = None,
    is_active: bool | None = None,
) -> QuerySet[CashRegister]:
    registers = _registers(ctx)
    if branch_id is not None:
        registers = registers.filter(branch=get_branch(ctx, branch_id))
    if integration_id is not None:
        registers = registers.filter(integration=get_integration(ctx, integration_id))
    if is_active is not None:
        registers = registers.filter(is_active=is_active)
    return registers.order_by("created_at", "id")


def get_cash_register(ctx: TenantContext, cash_register_id: uuid.UUID) -> CashRegister:
    register = _registers(ctx).filter(pk=cash_register_id).first()
    if register is None:
        raise NotFound(CASH_REGISTER_NOT_FOUND)
    return register
