"""SPEC-04's routes under ``/api/cash-registers/**`` (``tasks.md``: the registers' own file).

Every ``TenantViewSet`` route of the registers registers one ``CrossTenantCase`` per method here, in
the PR that adds it (design.md §9).

``SEEDS`` gives each organization an active register (``-caja``) and an inactive one
(``-caja-baja``) over the active link that ``branch_links`` seeded (its ``Branch`` is
``-vinculada``). The seeds run in module order, so that one already exists; reusing it creates no
second link, ``Branch`` nor integration that the helpers of ``branch_links``, ``integrations`` and
``tenancy`` would have to tell apart. Its rows carry the register, its ``Branch`` and its
integration, so a listing that leaks B's carries one of B's ids, and a register changed in B, or in
A while it is suspended, shows up as a changed row.

``GET /api/cash-registers/`` (T-INT-18) filters by the integration of the register of the
organization it is built for: built for B with A active, it names B's integration and is ``404``
(design.md §6.1); built for A it lists A's registers. ``GET /api/cash-registers/{id}/`` names the
register by id: B's with A active is ``404`` (AC-INT-20); A's own answers ``200``; both are
``READ``, so a suspended A still reads them (AC-INT-17).

``POST /api/cash-registers/`` (T-INT-40) names the ``Branch`` and the integration of that link,
whose Store the fake has: with B's and A active nothing is created (``404``, AC-INT-19, also in
``tests/integrations/api/test_cash_registers_create_api.py``); A's own answers ``201``; with A
suspended it is ``409 organization_suspended`` (AC-INT-17).

``PATCH /api/cash-registers/{id}/`` (a new name), ``POST …/deactivate/`` (the active register) and
``POST …/reactivate/`` (the inactive one) (T-INT-19) name B's register by id with A active
(``404``, AC-INT-20); A's own answers ``200``; with A suspended they are ``409
organization_suspended`` (AC-INT-17).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.common.tenancy.current import tenant_scope
from apps.integrations.models import BranchLink, CashRegister
from apps.tenancy.models import Organization
from tests.cross_tenant.registry import CrossTenantCase, Seed
from tests.integrations.test_cash_register_constraints import new_user
from tests.tenancy.api.probe import platform_ctx

REGISTERS = "api/cash-registers/"
_FIELDS = ("id", "branch_id", "integration_id", "name", "is_active", "deactivated_at")


def _create_registers(organization: Organization) -> None:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx), transaction.atomic():
        link = BranchLink.objects.for_tenant(ctx).get(branch__name=f"{organization.name}-vinculada")
        registers = CashRegister.objects.for_tenant(ctx)
        common: dict[str, Any] = {
            "branch_id": link.branch_id,
            "integration_id": link.integration_id,
            "origin": "manual",
            "created_by": new_user(),
        }
        registers.create(name=f"{organization.name}-caja", provider_ref="pos-1", **common)
        registers.create(
            name=f"{organization.name}-caja-baja",
            provider_ref="pos-2",
            is_active=False,
            deactivated_at=timezone.now(),
            **common,
        )


def _register(organization: Organization, suffix: str = "caja") -> CashRegister:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        return CashRegister.objects.for_tenant(ctx).get(name=f"{organization.name}-{suffix}")


def _register_rows(organization: Organization) -> frozenset[tuple[Any, ...]]:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        rows = list(CashRegister.objects.for_tenant(ctx).values_list(*_FIELDS))
    # The Branch and the integration of each register, by id: a leak of either shows up too.
    related = {(row[index],) for row in rows for index in (1, 2)}
    return frozenset(rows) | frozenset(related)


def _registers(organization: Organization) -> str:
    return f"/{REGISTERS}?integration_id={_register(organization).integration_id}"


def _one_register(organization: Organization) -> str:
    return f"/{REGISTERS}{_register(organization).pk}/"


def _renamed(organization: Organization) -> dict[str, str]:
    return {"name": f"{organization.name}-renombrada"}


def _all_registers(organization: Organization) -> str:
    return f"/{REGISTERS}"


def _new_register(organization: Organization) -> dict[str, str]:
    register = _register(organization)
    return {
        "branch_id": str(register.branch_id),
        "integration_id": str(register.integration_id),
        "name": f"{organization.name}-caja-nueva",
        "mode": "create",
    }


def _to_deactivate(organization: Organization) -> str:
    return f"/{REGISTERS}{_register(organization).pk}/deactivate/"


def _to_reactivate(organization: Organization) -> str:
    return f"/{REGISTERS}{_register(organization, 'caja-baja').pk}/reactivate/"


REGISTER = "api/cash-registers/<uuid:id>/"
CASES: tuple[CrossTenantCase, ...] = (
    CrossTenantCase(REGISTERS, "GET", _registers),
    CrossTenantCase(REGISTERS, "POST", _all_registers, body=_new_register),
    CrossTenantCase(REGISTER, "GET", _one_register),
    CrossTenantCase(REGISTER, "PATCH", _one_register, body=_renamed),
    CrossTenantCase("api/cash-registers/<uuid:id>/deactivate/", "POST", _to_deactivate),
    CrossTenantCase("api/cash-registers/<uuid:id>/reactivate/", "POST", _to_reactivate),
)
SEEDS: tuple[Seed, ...] = (Seed(create=_create_registers, rows=_register_rows),)
