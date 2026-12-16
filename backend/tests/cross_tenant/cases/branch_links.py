"""SPEC-04's routes under ``/api/branch-links/**`` (``tasks.md``: the links have their own file).

Every ``TenantViewSet`` route of the links registers one ``CrossTenantCase`` per method here, in the
PR that adds it (design.md §9).

``SEEDS`` gives each organization one link of a ``Branch`` of its own with an integration of its
own, named after the organization (``-vinculada``, ``-vinculo``), and an inactive link of a second
``Branch`` (``-desvinculada``) with that integration. The active one's Store exists in the fake and
its integration has a credential set, for what reaches the provider through the link
(``provider-pos`` here, the create of ``cases/cash_registers.py``). The seeds run in module order,
so this one goes before ``integrations`` and ``tenancy`` and cannot reuse their rows; their helpers
pick their own rows by name. Its rows carry the link, its ``Branch`` and its integration, so a
listing that leaks B's carries one of B's ids, and a link deactivated or reactivated in B, or in A
while it is suspended, shows up as a changed row.

``GET /api/branch-links/`` (T-INT-16) filters by the integration of the link of the organization it
is built for: built for B with A active, it names B's integration and is ``404`` (design.md §6.1);
built for A it lists A's link. ``GET /api/branch-links/{id}/`` names the link by id: B's with A
active is ``404`` (AC-INT-20); A's own answers ``200``; both are ``READ``, so a suspended A still
reads them.

``POST /api/branch-links/`` (T-INT-38) names a ``Branch`` without a link (``-por-vincular``) and the
integration of ``cases/integrations.py`` (``-cuenta``, the one with a credential set: the fake makes
a Store). With B's ids and A active nothing is created (``404``, AC-INT-34, also in
``tests/integrations/api/test_branch_links_create_api.py``); A's own answers ``201``; with A
suspended it is ``409 organization_suspended`` (AC-INT-17).

``GET /api/branch-links/{id}/provider-pos/`` (T-INT-40) names the link by id: B's with A active is
``404`` and the provider is not called; A's own answers ``200``, also with A suspended (``READ``).

``POST /api/branch-links/{id}/deactivate/`` and ``/reactivate/`` (T-INT-17) name B's active and
inactive link by id with A active (``404``, AC-INT-20); A's own answers ``200``; with A suspended
they are ``409 organization_suspended`` (AC-INT-17).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.utils import timezone

from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import EnsureStore
from apps.integrations.models import BranchLink, Integration
from apps.tenancy.models import Branch, Organization
from tests.cross_tenant.cases.integrations import token_of, with_set
from tests.cross_tenant.registry import CrossTenantCase, Seed
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.test_branch_link_constraints import insert, new_branch, new_integration
from tests.tenancy.api.probe import platform_ctx

LINKS = "api/branch-links/"
_FIELDS = ("id", "branch_id", "integration_id", "store_ref", "is_active", "deactivated_at")


def _create_link(organization: Organization) -> None:
    branch = new_branch(organization, f"{organization.name}-vinculada")
    integration = new_integration(organization, f"{organization.name}-vinculo")
    with_set(organization, integration)
    request = EnsureStore(
        f"{organization.name}-store", "Local", {"location": "Av. Siempreviva 742"}
    )
    store = fake(token=token_of(organization)).ensure_store(request)
    insert(branch, integration, store_ref=store.value, store_origin="created")
    unlinked = new_branch(organization, f"{organization.name}-desvinculada")
    insert(unlinked, integration, is_active=False, deactivated_at=timezone.now())
    new_branch(organization, f"{organization.name}-por-vincular")


def _link(organization: Organization, *, active: bool = True) -> BranchLink:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        return BranchLink.objects.for_tenant(ctx).filter(is_active=active).get()


def _link_rows(organization: Organization) -> frozenset[tuple[Any, ...]]:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        rows = list(BranchLink.objects.for_tenant(ctx).values_list(*_FIELDS))
    # The Branch and the integration of each link, by id: a leak of either shows up too.
    related = {(row[index],) for row in rows for index in (1, 2)}
    return frozenset(rows) | frozenset(related)


def _links(organization: Organization) -> str:
    return f"/{LINKS}?integration_id={_link(organization).integration_id}"


def _one_link(organization: Organization) -> str:
    return f"/{LINKS}{_link(organization).pk}/"


def _all_links(organization: Organization) -> str:
    return f"/{LINKS}"


def _new_link(organization: Organization) -> Mapping[str, Any]:
    ctx = platform_ctx(organization)
    name = organization.name
    with tenant_scope(ctx):
        branch = Branch.objects.for_tenant(ctx).get(name=f"{name}-por-vincular")
        integration = Integration.objects.for_tenant(ctx).get(name=f"{name}-cuenta")
    return {
        "branch_id": str(branch.pk),
        "integration_id": str(integration.pk),
        "store_mode": "create",
        "data": {"location": "Av. Siempreviva 742"},
    }


def _pos(organization: Organization) -> str:
    return f"{_one_link(organization)}provider-pos/"


def _to_deactivate(organization: Organization) -> str:
    return f"/{LINKS}{_link(organization).pk}/deactivate/"


def _to_reactivate(organization: Organization) -> str:
    return f"/{LINKS}{_link(organization, active=False).pk}/reactivate/"


CASES: tuple[CrossTenantCase, ...] = (
    CrossTenantCase(LINKS, "GET", _links),
    CrossTenantCase(LINKS, "POST", _all_links, body=_new_link),
    CrossTenantCase("api/branch-links/<uuid:id>/", "GET", _one_link),
    CrossTenantCase("api/branch-links/<uuid:id>/provider-pos/", "GET", _pos),
    CrossTenantCase("api/branch-links/<uuid:id>/deactivate/", "POST", _to_deactivate),
    CrossTenantCase("api/branch-links/<uuid:id>/reactivate/", "POST", _to_reactivate),
)
SEEDS: tuple[Seed, ...] = (Seed(create=_create_link, rows=_link_rows),)
