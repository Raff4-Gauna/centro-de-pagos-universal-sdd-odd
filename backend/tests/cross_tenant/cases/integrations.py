"""SPEC-04's routes under ``/api/integrations/**`` and ``/api/integration-providers/``.

Every ``TenantViewSet`` route of the module registers one ``CrossTenantCase`` per method here, in
the PR that adds it (design.md §9; ``tasks.md``: the links and the registers have their own files,
``cases/branch_links.py`` and ``cases/cash_registers.py``).

``SEEDS`` gives each organization one integration with a sealed credential set (synthetic values).
Its rows carry the webhook route key, the connection state and the credential set (its version and
ciphertext), so a regeneration, a connection test or a replacement that lands on B, or on A while it
is suspended, shows up as a changed row.

``POST /api/integrations/{id}/test-connection/`` (T-INT-29) names the integration by id: B's with
A active is ``404`` and the provider is not called (AC-INT-10); A's own answers ``200`` with the
fake's default answer; with A suspended it is ``409 organization_suspended`` (Q-417 a)).

``POST /api/integrations/{id}/webhook-key/regenerate/`` (T-INT-13) names the integration by id: B's
with A active is ``404`` (AC-INT-10); A's own answers ``200`` with A's new key; with A suspended it
is ``409 organization_suspended`` (AC-INT-17).

``PUT /api/integrations/{id}/credentials/`` (T-INT-32) names the integration by id: B's with A
active is ``404`` and the provider is not called (AC-INT-10); A's own answers ``200`` with the
fake's default answer. The body is always the seed's own token, so the account the test returns is
A's own every time and a repeated step is the same account (RN-INT-19), never a mismatch; with A
suspended it is ``409 organization_suspended`` and the set is kept (AC-INT-17).

``POST /api/integrations/{id}/deactivate/`` and ``…/disconnect/`` (T-INT-33) name the seed's active
integration, ``…/reactivate/`` the disconnected one (``-baja``, without a set nor an account) with
new credentials (T-INT-34; its path that calls the provider and writes a set), by id: B's with A
active is ``404`` (AC-INT-10); A's own answers ``200``; with A suspended they are ``409
organization_suspended`` and nothing changes (AC-INT-17). Reactivating an inactive one without a
body is checked across organizations in ``tests/integrations/api/test_lifecycle_api.py``.

``GET /api/integrations/`` (T-INT-22) names no object: built for B with A active it lists A's
integrations only, and B's (id, name, webhook route key) must not show up in it.
``GET /api/integrations/{id}/`` names the integration by id: B's with A active is ``404``
(AC-INT-10); A's own answers ``200``. Both are ``READ``: a suspended A still reads them (AC-INT-17).
``GET /api/integrations/{id}/capabilities/`` (T-INT-23) is the same: B's with A active is ``404``,
A's own ``200`` (every role), also with A suspended.

``GET /api/integrations/{id}/provider-stores/`` (T-INT-38) too: B's is ``404`` and the provider is
not called; A's own answers ``200`` with the fake's Stores, also with A suspended (``READ``).

``PATCH /api/integrations/{id}/`` (T-INT-30, a new name) names the integration by id: B's with A
active is ``404`` (AC-INT-10); A's own answers ``200``; with A suspended it is ``409
organization_suspended`` and nothing changes (AC-INT-17).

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

from django.db import transaction
from django.utils import timezone

from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.credential_cipher import seal
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.tenancy.models import Organization
from tests.cross_tenant.registry import CrossTenantCase, Seed
from tests.integrations.test_integration_constraints import insert
from tests.tenancy.api.probe import platform_ctx
from tests.tenancy.locking import system_ctx

INTEGRATIONS = "api/integrations/"
PROVIDERS = "api/integration-providers/"
_FIELDS = (
    "id",
    "name",
    "status",
    "webhook_route_key",
    "connection_status",
    "connection_reason",
    "connection_checked_at",
    "account_id",
)


def _name_of(organization: Organization) -> str:
    """The integration of this seed: other seeds (``cases/branch_links.py``) add their own."""
    return f"{organization.name}-cuenta"


def token_of(organization: Organization) -> str:
    """The seed's synthetic token; the replacement case sends it again (same account)."""
    return f"fake-token-{organization.name}"


def _create_integration(organization: Organization) -> None:
    """The active integration with its set and the disconnected one, which has none."""
    with_set(organization, insert(organization, _name_of(organization)))
    now = timezone.now()
    disconnected = {"status": "disconnected", "deactivated_at": now, "disconnected_at": now}
    insert(organization, f"{_name_of(organization)}-baja", **disconnected)


def with_set(organization: Organization, integration: Integration) -> None:
    """Its credential set: a connection test needs one to reach the provider."""
    secrets = {"api_token": token_of(organization)}
    sealed = seal(get_keyring(), organization.id, integration.pk, secrets)
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        CredentialSet.objects.for_tenant(ctx).create(
            integration=integration,
            version=1,
            key_id=sealed.key_id,
            format_version=sealed.format_version,
            ciphertext=sealed.blob,
            public_fields={},
            secret_field_names=sorted(secrets),
            credentials_updated_at=timezone.now(),
            updated_by_id=integration.created_by_id,
        )


def _integration_rows(organization: Organization) -> frozenset[tuple[Any, ...]]:
    ctx = platform_ctx(organization)
    with tenant_scope(ctx):
        rows = set(Integration.objects.for_tenant(ctx).values_list(*_FIELDS))
        for row in CredentialSet.objects.for_tenant(ctx).values_list("id", "version", "ciphertext"):
            rows.add((*row[:2], bytes(row[2])))
        return frozenset(rows)


def _integration_url(organization: Organization, action: str, suffix: str = "") -> str:
    ctx = platform_ctx(organization)
    name = f"{_name_of(organization)}{suffix}"
    with tenant_scope(ctx):
        integration = Integration.objects.for_tenant(ctx).filter(name=name).get()
    return f"/{INTEGRATIONS}{integration.pk}/{action}"


def _integrations(organization: Organization) -> str:
    return f"/{INTEGRATIONS}"


def _one_integration(organization: Organization) -> str:
    return _integration_url(organization, "")


def _capabilities(organization: Organization) -> str:
    return _integration_url(organization, "capabilities/")


def _stores(organization: Organization) -> str:
    return _integration_url(organization, "provider-stores/")


def _to_regenerate(organization: Organization) -> str:
    return _integration_url(organization, "webhook-key/regenerate/")


def _to_test(organization: Organization) -> str:
    return _integration_url(organization, "test-connection/")


def _to_replace(organization: Organization) -> str:
    return _integration_url(organization, "credentials/")


def _same_credentials(organization: Organization) -> Mapping[str, Any]:
    return {"credentials": {"api_token": token_of(organization)}}


def _to_deactivate(organization: Organization) -> str:
    return _integration_url(organization, "deactivate/")


def _to_reactivate(organization: Organization) -> str:
    return _integration_url(organization, "reactivate/", "-baja")


def _new_credentials(organization: Organization) -> Mapping[str, Any]:
    """Of an account of its own: the active integration of the seed may hold the seed's."""
    return {"credentials": {"api_token": f"{token_of(organization)}-baja"}}


def _to_disconnect(organization: Organization) -> str:
    return _integration_url(organization, "disconnect/")


def _new_integration(organization: Organization) -> Mapping[str, Any]:
    """A fresh name and account on every call: each step that reaches the service creates one."""
    unique = uuid.uuid4().hex[:12]
    return {
        "provider_code": "fake",
        "name": f"Nueva {unique}",
        "environment": "test",
        "credentials": {"api_token": f"fake-{unique}"},
    }


def _renamed(organization: Organization) -> Mapping[str, Any]:
    return {"name": f"{_name_of(organization)}-renombrada"}


def _catalog(organization: Organization) -> str:
    return f"/{PROVIDERS}"


CASES: tuple[CrossTenantCase, ...] = (
    CrossTenantCase(INTEGRATIONS, "GET", _integrations),
    CrossTenantCase(INTEGRATIONS, "POST", _integrations, body=_new_integration),
    CrossTenantCase("api/integrations/<uuid:id>/", "GET", _one_integration),
    CrossTenantCase("api/integrations/<uuid:id>/", "PATCH", _one_integration, body=_renamed),
    CrossTenantCase("api/integrations/<uuid:id>/capabilities/", "GET", _capabilities),
    CrossTenantCase("api/integrations/<uuid:id>/provider-stores/", "GET", _stores),
    CrossTenantCase(PROVIDERS, "GET", _catalog),
    CrossTenantCase("api/integrations/<uuid:id>/webhook-key/regenerate/", "POST", _to_regenerate),
    CrossTenantCase("api/integrations/<uuid:id>/test-connection/", "POST", _to_test),
    CrossTenantCase(
        "api/integrations/<uuid:id>/credentials/", "PUT", _to_replace, body=_same_credentials
    ),
    CrossTenantCase("api/integrations/<uuid:id>/deactivate/", "POST", _to_deactivate),
    CrossTenantCase(
        "api/integrations/<uuid:id>/reactivate/", "POST", _to_reactivate, body=_new_credentials
    ),
    CrossTenantCase("api/integrations/<uuid:id>/disconnect/", "POST", _to_disconnect),
)
SEEDS: tuple[Seed, ...] = (Seed(create=_create_integration, rows=_integration_rows),)
