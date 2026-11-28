"""``CashRegister``: the constraints of design.md §5 and its composite key to the link (T-INT-04).

Tested on the model, without services (ADR-0002 §2): a register only exists over a link of its
own ``Branch`` with its own integration, in its own organization, also for a row written by raw SQL
(RN-INT-12, RN-INT-13, AC-INT-19, design.md §5.1); its name is unique without case among the active
registers of one link and its provider reference once per integration (Q-413 a)); origin, name,
reference and activity date are checked. Whether the link must be **active** to create one is the
service's decision (RN-INT-12, T-INT-19): the database only asks that the link exists.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.querysets import HardDeleteForbidden, TenantScopeError
from apps.identity.models import User
from apps.integrations.models import BranchLink, CashRegister, Integration
from apps.tenancy.models import Branch, Organization
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

INACTIVE: dict[str, Any] = {"is_active": False, "deactivated_at": timezone.now()}


def new_user() -> User:
    suffix = uuid.uuid4().hex[:12]
    return User.objects.create_user(google_sub=f"sub-{suffix}", email=f"{suffix}@hub.test")


def new_branch(organization: Organization, name: str = "Centro") -> Branch:
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        return Branch.objects.for_tenant(ctx).create(name=name)


def new_integration(organization: Organization, name: str = "Cuenta 1") -> Integration:
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        return Integration.objects.for_tenant(ctx).create(
            provider_code="fake", name=name, environment="test", created_by=new_user()
        )


def new_link(branch: Branch, integration: Integration, **fields: Any) -> BranchLink:
    ctx = system_ctx(integration.organization_id)
    with tenant_scope(ctx), transaction.atomic():
        return BranchLink.objects.for_tenant(ctx).create(
            branch=branch,
            integration=integration,
            store_origin="none",
            created_by=new_user(),
            **fields,
        )


def linked(
    organization: Organization, branch: str = "Centro", account: str = "Cuenta 1"
) -> BranchLink:
    return new_link(new_branch(organization, branch), new_integration(organization, account))


def insert(link: BranchLink, name: str = "Caja 1", **fields: Any) -> CashRegister:
    values: dict[str, Any] = {
        "provider_ref": f"pos-{uuid.uuid4().hex[:8]}",
        "origin": "manual",
        "created_by": new_user(),
        **fields,
    }
    ctx = system_ctx(link.organization_id)
    with tenant_scope(ctx), transaction.atomic():
        return CashRegister.objects.for_tenant(ctx).create(
            branch_id=link.branch_id, integration_id=link.integration_id, name=name, **values
        )


def constraint_of(error: pytest.ExceptionInfo[IntegrityError]) -> str:
    return str(error.value.__cause__.diag.constraint_name)  # type: ignore[union-attr]


def raw_insert(organization_id: uuid.UUID, branch_id: uuid.UUID, integration_id: uuid.UUID) -> None:
    """A row written without the ORM: only the database stands between it and another tenant."""
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO integrations_cashregister (id, organization_id, branch_id, integration_id,"
            " name, provider_ref, origin, is_active, created_by_id, created_at, updated_at)"
            " VALUES (%s, %s, %s, %s, 'Caja', %s, 'manual', true, %s, now(), now())",
            [
                uuid.uuid4(),
                organization_id,
                branch_id,
                integration_id,
                uuid.uuid4().hex,
                new_user().pk,
            ],
        )


def register_count() -> int:
    return CashRegister.objects.unscoped(PLATFORM).count()


# --- RN-INT-12 / RN-INT-13: the composite key to the link (AC-INT-19) ---


@pytest.mark.parametrize("foreign", ["branch", "integration", "both"])
def test_AC_INT_19_cash_register_mixing_organizations_is_rejected(foreign: str) -> None:
    org_a, org_b = new_org("A"), new_org("B")
    link_a, link_b = linked(org_a), linked(org_b)
    branch_id = link_b.branch_id if foreign in ("branch", "both") else link_a.branch_id
    integration_id = (
        link_b.integration_id if foreign in ("integration", "both") else link_a.integration_id
    )

    with pytest.raises(IntegrityError) as raised:
        raw_insert(org_a.id, branch_id, integration_id)

    assert constraint_of(raised) == "cash_register_link_same_org"
    assert register_count() == 0
    raw_insert(org_a.id, link_a.branch_id, link_a.integration_id)  # its own link: accepted
    assert register_count() == 1


def test_AC_INT_19_cash_register_without_link_is_rejected() -> None:
    organization = new_org("A")
    centro, sur = new_branch(organization, "Centro"), new_branch(organization, "Sur")
    integration = new_integration(organization)
    new_link(centro, integration)

    # Same organization, but no link between Sur and the integration.
    with pytest.raises(IntegrityError) as raised:
        raw_insert(organization.id, sur.id, integration.id)
    assert constraint_of(raised) == "cash_register_link_same_org"

    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), pytest.raises(IntegrityError) as raised, transaction.atomic():
        CashRegister.objects.for_tenant(ctx).create(
            branch=sur,
            integration=integration,
            name="Caja",
            provider_ref="pos-1",
            origin="manual",
            created_by=new_user(),
        )
    assert constraint_of(raised) == "cash_register_link_same_org"
    assert register_count() == 0


def test_AC_INT_19_inactive_link_still_holds_its_registers() -> None:
    """The base asks for the link, not for an active one: that is the service's (RN-INT-12)."""
    link = linked(new_org("A"))
    ctx = system_ctx(link.organization_id)
    link.is_active, link.deactivated_at = False, timezone.now()
    with tenant_scope(ctx), transaction.atomic():
        link.save()

    insert(link)

    assert register_count() == 1


# --- Q-413 a): name and provider reference ---


@pytest.mark.parametrize("name", ["Caja 1", "caja 1", "CAJA 1"])
def test_Q_413_active_name_unique_per_link(name: str) -> None:
    organization = new_org("A")
    link = linked(organization)
    insert(link, "Caja 1")

    with pytest.raises(IntegrityError) as raised:
        insert(link, name)
    assert constraint_of(raised) == "cash_register_unique_active_name"

    # Another link (another branch, or another integration of the same branch) and another
    # organization are free; so is the name of an inactive register.
    insert(new_link(new_branch(organization, "Sur"), link.integration), "Caja 1")
    insert(new_link(link.branch, new_integration(organization, "Dos")), "Caja 1")
    insert(linked(new_org("B")), "Caja 1")
    insert(link, "Caja 2", **INACTIVE)
    insert(link, "Caja 2")
    assert register_count() == 6


def test_Q_413_provider_ref_unique_per_integration() -> None:
    organization = new_org("A")
    link = linked(organization)
    other_branch = new_link(new_branch(organization, "Sur"), link.integration)
    insert(link, "Caja 1", provider_ref="pos-1")

    for target, fields in ((other_branch, {}), (link, INACTIVE)):
        with pytest.raises(IntegrityError) as raised:
            insert(target, "Caja 9", provider_ref="pos-1", **fields)
        assert constraint_of(raised) == "cash_register_unique_provider_ref"

    # Another integration, or another organization, may hold the same reference.
    insert(new_link(link.branch, new_integration(organization, "Dos")), provider_ref="pos-1")
    insert(linked(new_org("B")), provider_ref="pos-1")
    assert register_count() == 3


@pytest.mark.parametrize(
    ("fields", "constraint"),
    [
        ({"name": ""}, "cash_register_name_not_blank"),
        ({"provider_ref": ""}, "cash_register_provider_ref_not_blank"),
        ({"origin": "none"}, "cash_register_origin_valid"),
        ({"origin": "guessed"}, "cash_register_origin_valid"),
        ({"is_active": False}, "cash_register_active_coherent"),
        ({"deactivated_at": timezone.now()}, "cash_register_active_coherent"),
    ],
)
def test_Q_413_register_checks(fields: dict[str, Any], constraint: str) -> None:
    link = linked(new_org("A"))

    with pytest.raises(IntegrityError) as raised:
        insert(link, **fields)

    assert constraint_of(raised) == constraint


def test_Q_413_valid_origins_and_defaults() -> None:
    link = linked(new_org("A"))

    created = [
        insert(link, f"Caja {origin}", origin=origin)
        for origin in ("created", "imported", "manual")
    ]

    row = CashRegister.objects.unscoped(PLATFORM).get(pk=created[0].pk)
    assert (row.is_active, row.deactivated_at) == (True, None)
    assert register_count() == 3


# --- Targets, indexes and the tenant base ---


def test_RN_INT_13_org_id_pair_is_the_charges_target_and_listing_index() -> None:
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, CashRegister._meta.db_table)

    target = constraints["cash_register_org_id_uniq"]
    assert target["unique"] is True
    assert target["columns"] == ["organization_id", "id"]
    listing = constraints["cash_register_org_link_active"]
    assert listing["index"] is True
    assert listing["columns"] == [
        "organization_id",
        "branch_id",
        "integration_id",
        "is_active",
        "name",
    ]


def test_RN_INT_13_registers_fail_closed_are_never_deleted_and_repr_is_the_pk() -> None:
    link = linked(new_org("A"))
    register = insert(link, "Caja secreta", provider_ref="pos-repr")

    with pytest.raises(TenantScopeError):
        list(CashRegister.objects.all())
    with tenant_scope(system_ctx(link.organization_id)), pytest.raises(HardDeleteForbidden):
        register.delete()
    with pytest.raises(HardDeleteForbidden):
        CashRegister.objects.for_tenant(system_ctx(link.organization_id)).delete()
    for text in (str(register), repr(register)):
        assert str(register.pk) in text
        assert "pos-repr" not in text
        assert "Caja secreta" not in text
    assert register_count() == 1
