"""SPEC-04's routes under ``/api/integrations/**`` and ``/api/integration-providers/``.

Every ``TenantViewSet`` route of the module registers one ``CrossTenantCase`` per method here, in
the PR that adds it (design.md §9; ``tasks.md``: the links and the registers have their own files,
``cases/branch_links.py`` and ``cases/cash_registers.py``).

``SEEDS`` gives each organization one integration. Its rows carry the webhook route key, so a
regeneration that lands on B, or on A while it is suspended, shows up as a changed row.

``POST /api/integrations/{id}/webhook-key/regenerate/`` (T-INT-13) names the integration by id: B's
with A active is ``404`` (AC-INT-10); A's own answers ``200`` with A's new key; with A suspended it
is ``409 organization_suspended`` (AC-INT-17).

``GET /api/integrations/`` (T-INT-22) names no object: built for B with A active it lists A's
integrations only, and B's (id, name, webhook route key) must not show up in it.
``GET /api/integrations/{id}/`` names the integration by id: B's with A active is ``404``
(AC-INT-10); A's own answers ``200``. Both are ``READ``: a suspended A still reads them (AC-INT-17).
``GET /api/integrations/{id}/capabilities/`` (T-INT-23) is the same: B's with A active is ``404``,
A's own ``200`` (every role), also with A suspended.

``POST /api/integrations/`` (T-INT-25) names no object: built for B with A active it creates in A
(the route has no object to refuse), so each body has a name and an account of its own, built when
the harness asks for it; the fake provider is on for the whole suite (``conftest.py``). A's own
answers ``201``; with A suspended it is ``409 organization_suspended`` and nothing is created
(AC-INT-17).

``GET /api/integration-providers/`` (T-INT-21) names no object: the catalog is the same for every
organization and carries no rows, so the suite checks the organization's denials (unknown, B's,
the operator's ``404``) and that A's owner reads it, also suspended (``READ``, AC-INT-17).
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from apps.common.tenancy.current import tenant_scope
from apps.integrations.models import Integration
from apps.tenancy.models import Organization
from tests.cross_tenant.registry import CrossTenantCase, Seed
from tests.integrations.test_integration_constraints import insert
from tests.tenancy.api.probe import platform_ctx

INTEGRATIONS = "api/integrations/"
PROVIDERS = "api/integration-providers/"
_FIELDS = ("id", "name", "status", "webhook_route_key")


def _name_of(organization: Organization) -> str:
    """The integration of this seed: other seeds (``cases/branch_links.py``) add their own."""
    return f"{organization.name}-cuenta"


def _create_integration(organization: Organization) -> None:
    insert(organization, _name_of(organization))


def _integration_rows(organization: Organization) -> frozenset[tuple[Any, ...]]:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        return frozenset(Integration.objects.for_tenant(ctx).values_list(*_FIELDS))


def _integration_url(organization: Organization, action: str) -> str:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        integration = Integration.objects.for_tenant(ctx).filter(name=_name_of(organization)).get()
    return f"/{INTEGRATIONS}{integration.pk}/{action}"


def _integrations(organization: Organization) -> str:
    return f"/{INTEGRATIONS}"


def _one_integration(organization: Organization) -> str:
    return _integration_url(organization, "")


def _capabilities(organization: Organization) -> str:
    return _integration_url(organization, "capabilities/")


def _to_regenerate(organization: Organization) -> str:
    return _integration_url(organization, "webhook-key/regenerate/")


def _new_integration(organization: Organization) -> Mapping[str, Any]:
    """A fresh name and account on every call: each step that reaches the service creates one."""
    unique = uuid.uuid4().hex[:12]
    return {
        "provider_code": "fake",
        "name": f"Nueva {unique}",
        "environment": "test",
        "credentials": {"api_token": f"fake-{unique}"},
    }


def _catalog(organization: Organization) -> str:
    return f"/{PROVIDERS}"


CASES: tuple[CrossTenantCase, ...] = (
    CrossTenantCase(INTEGRATIONS, "GET", _integrations),
    CrossTenantCase(INTEGRATIONS, "POST", _integrations, body=_new_integration),
    CrossTenantCase("api/integrations/<uuid:id>/", "GET", _one_integration),
    CrossTenantCase("api/integrations/<uuid:id>/capabilities/", "GET", _capabilities),
    CrossTenantCase(PROVIDERS, "GET", _catalog),
    CrossTenantCase("api/integrations/<uuid:id>/webhook-key/regenerate/", "POST", _to_regenerate),
)
SEEDS: tuple[Seed, ...] = (Seed(create=_create_integration, rows=_integration_rows),)
