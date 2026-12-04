"""``selectors/usability.py::get_usable_cash_register`` (RF-INT-11, RN-INT-14, RN-INT-26; T-INT-18).

AC-INT-18: an inactive register, one of an inactive ``Branch`` and one whose link is inactive are
not usable, each with its reason. AC-INT-40: an ``admin`` deactivates the link; the register stays
active and stops being usable. AC-INT-43: reactivating the link makes it usable again. AC-INT-46:
a register over an integration that is no longer active is not usable, also after reactivating its
link, until the integration is active again. A register of another organization is the ``404`` of
one that does not exist (RN-INT-09). On the real database; values are synthetic.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.common.authz.roles import Role
from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.integrations.models import BranchLink, CashRegister, Integration
from apps.integrations.selectors.usability import (
    CashRegisterNotUsable,
    CashRegisterNotUsableReason,
    get_usable_cash_register,
)
from apps.integrations.services.branch_links import deactivate_link, reactivate_link
from apps.tenancy.models import Branch, Organization
from tests.integrations.test_cash_register_constraints import INACTIVE, insert, linked
from tests.tenancy.locking import PLATFORM, add_member, new_org, system_ctx, user_ctx

pytestmark = pytest.mark.django_db

_R = CashRegisterNotUsableReason


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def admin_of(organization: Organization) -> TenantContext:
    return user_ctx(add_member(organization, f"admin-{uuid.uuid4().hex[:8]}", Role.ADMIN))


def usable(register: CashRegister, integration_id: uuid.UUID | None = None) -> CashRegister:
    """As SPEC-06 asks it, under the tenant the request runs in."""
    ctx = system_ctx(register.organization_id)
    with tenant_scope(ctx):
        return get_usable_cash_register(ctx, register.pk, integration_id or register.integration_id)


def reason_of(register: CashRegister, integration_id: uuid.UUID | None = None) -> str:
    with pytest.raises(CashRegisterNotUsable) as refused:
        usable(register, integration_id)
    return refused.value.reason


def update(model: Any, pk: uuid.UUID, **fields: Any) -> None:
    model.objects.unscoped(PLATFORM).filter(pk=pk).update(**fields)


def switch_link(admin: TenantContext, link: BranchLink, *, active: bool) -> None:
    with tenant_scope(admin):
        (reactivate_link if active else deactivate_link)(admin, link.pk)


def register_state(register: CashRegister) -> tuple[bool, Any]:
    row = CashRegister.objects.unscoped(PLATFORM).get(pk=register.pk)
    return row.is_active, row.deactivated_at


def test_RN_INT_26_active_register_on_active_link_is_usable(org_a: Organization) -> None:
    register = insert(linked(org_a))

    assert usable(register).pk == register.pk


def test_AC_INT_18_inactive_cash_register_not_usable(org_a: Organization) -> None:
    register = insert(linked(org_a), **INACTIVE)

    assert reason_of(register) == _R.INACTIVE


def test_AC_INT_18_cash_register_of_inactive_branch_not_usable(org_a: Organization) -> None:
    register = insert(linked(org_a))
    update(Branch, register.branch_id, is_active=False, deactivated_at=timezone.now())

    assert reason_of(register) == _R.BRANCH_INACTIVE
    assert register_state(register) == (True, None)


def test_AC_INT_18_cash_register_of_inactive_link_not_usable(org_a: Organization) -> None:
    link = linked(org_a)
    register = insert(link)
    update(BranchLink, link.pk, is_active=False, deactivated_at=timezone.now())

    assert reason_of(register) == _R.BRANCH_LINK_INACTIVE


def test_RN_INT_26_register_of_another_integration_not_usable(org_a: Organization) -> None:
    register = insert(linked(org_a))
    other = linked(org_a, "Norte", "Cuenta 2")

    assert reason_of(register, other.integration_id) == _R.OTHER_INTEGRATION
    assert reason_of(register, uuid.uuid4()) == _R.OTHER_INTEGRATION


def test_AC_INT_40_link_deactivated_cash_register_stays_active_not_usable(
    org_a: Organization,
) -> None:
    link = linked(org_a)
    register = insert(link)
    assert usable(register).pk == register.pk

    switch_link(admin_of(org_a), link, active=False)

    assert register_state(register) == (True, None)
    assert reason_of(register) == _R.BRANCH_LINK_INACTIVE


def test_AC_INT_43_reactivated_link_makes_register_usable_again(org_a: Organization) -> None:
    link = linked(org_a)
    register = insert(link)
    admin = admin_of(org_a)
    switch_link(admin, link, active=False)

    switch_link(admin, link, active=True)

    assert usable(register).pk == register.pk


@pytest.mark.parametrize("status", ["inactive", "disconnected"])
def test_AC_INT_46_register_of_inactive_integration_not_usable_until_active(
    org_a: Organization, status: str
) -> None:
    link = linked(org_a)
    register = insert(link)
    admin = admin_of(org_a)
    switch_link(admin, link, active=False)
    now = timezone.now()
    gone: dict[str, Any] = {"status": status, "deactivated_at": now}
    if status == "disconnected":
        gone["disconnected_at"] = now
    update(Integration, link.integration_id, **gone)

    switch_link(admin, link, active=True)

    assert reason_of(register) == _R.INTEGRATION_INACTIVE
    back = {"status": "active", "deactivated_at": None, "disconnected_at": None}
    update(Integration, link.integration_id, **back)
    assert usable(register).pk == register.pk


def test_RN_INT_09_register_of_other_org_is_not_found(org_a: Organization) -> None:
    foreign = insert(linked(new_org("B")))
    ctx = system_ctx(org_a.id)

    with tenant_scope(ctx), pytest.raises(NotFound) as missing:
        get_usable_cash_register(ctx, foreign.pk, foreign.integration_id)
    with tenant_scope(ctx), pytest.raises(NotFound) as unknown:
        get_usable_cash_register(ctx, uuid.uuid4(), foreign.integration_id)

    assert str(missing.value.detail) == str(unknown.value.detail)
