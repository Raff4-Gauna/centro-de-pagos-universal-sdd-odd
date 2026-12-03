"""Disconnect an integration (``integration_lifecycle.py::disconnect_integration``; T-INT-11).

On the real database (design.md §4.5): the credential set is deleted, the integration becomes
``disconnected`` and ``unverified`` keeping its ``account_id`` without reserving it, its links and
registers do not change (RN-INT-24, Q-408, Q-425, Q-427); with ``pending`` charges, per the
``PendingChargesPort``, nothing changes; disconnecting a disconnected one is a rejected transition
(AC-INT-25); ``checks.py`` refuses ``apps.charges`` installed without its own port. Values are
synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.apps import apps
from django.core.checks.registry import registry
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, transaction
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import NotFound

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations import checks
from apps.integrations.errors import InvalidTransition
from apps.integrations.models import BranchLink, CashRegister, CredentialSet
from apps.integrations.services import ports
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.integration_lifecycle import (
    PendingCharges,
    disconnect_integration,
)
from apps.tenancy.models import Branch
from tests.integrations.services.test_lifecycle_deactivate_reactivate import (
    DISCONNECTED,
    INACTIVE,
    admin_of,
    new_integration,
    scoped,
    stored,
)
from tests.tenancy.locking import PLATFORM, new_org, set_status, system_ctx

pytestmark = pytest.mark.django_db

THIS_MODULE = "tests.integrations.services.test_disconnect"


class PendingChargesFake:
    """A charges module with a ``pending`` charge on every integration."""

    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> bool:
        return True


class OwnChargesPort:
    """A charges module's own port without pending charges (what SPEC-06 registers)."""

    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> bool:
        return False


class NotABoolPort:
    def has_pending_charges(self, ctx: TenantContext, integration_id: uuid.UUID) -> object:
        return None


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


@pytest.fixture
def charges_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """As if SPEC-06's ``apps.charges`` were in ``INSTALLED_APPS`` (it does not exist yet)."""
    installed = apps.is_installed
    monkeypatch.setattr(
        apps, "is_installed", lambda name: name == ports.CHARGES_APP or installed(name)
    )


def credential_sets(integration: Any) -> Any:
    return CredentialSet.objects.unscoped(PLATFORM).filter(integration=integration)


# --- Happy paths ---


@pytest.mark.parametrize("state", [{}, INACTIVE], ids=["active", "inactive"])
def test_AC_INT_33_disconnect_deletes_set_keeps_account_and_links(
    state: dict[str, Any], recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = new_integration(organization, **state)
    ctx = system_ctx(organization.id)
    with tenant_scope(ctx), transaction.atomic():
        branch = Branch.objects.for_tenant(ctx).create(name="Centro")
        link = BranchLink.objects.for_tenant(ctx).create(
            branch=branch,
            integration=integration,
            store_origin="manual",
            store_ref="store-1",
            created_by_id=integration.created_by_id,
        )
        register = CashRegister.objects.for_tenant(ctx).create(
            branch=branch,
            integration=integration,
            name="Caja 1",
            provider_ref="pos-1",
            origin="manual",
            created_by_id=integration.created_by_id,
        )
    assert credential_sets(integration).exists()

    result = scoped(disconnect_integration, admin_of(organization), integration.id)

    after = stored(integration)
    assert (result.status, after.status) == ("disconnected", "disconnected")
    assert not credential_sets(integration).exists()
    assert after.disconnected_at is not None
    # From active it gets its deactivation date; from inactive it keeps its own.
    if state:
        assert after.deactivated_at == integration.deactivated_at
    else:
        assert after.deactivated_at == after.disconnected_at
    assert after.account_id == "X"
    assert (after.connection_status, after.connection_reason) == ("unverified", None)
    assert (after.connection_checked_at, after.account_unconfirmed) == (None, False)
    link_after = BranchLink.objects.unscoped(PLATFORM).get(pk=link.pk)
    register_after = CashRegister.objects.unscoped(PLATFORM).get(pk=register.pk)
    assert (link_after.is_active, link_after.store_ref) == (True, "store-1")
    assert (register_after.is_active, register_after.provider_ref) == (True, "pos-1")
    [event] = recorded.events
    assert event.action == "integration.disconnected"
    assert event.metadata == {"integration_id": str(integration.pk)}


def test_AC_INT_38_disconnected_frees_account() -> None:
    org_a, org_b = new_org("A"), new_org("B")
    held = new_integration(org_b, account="X")

    scoped(disconnect_integration, admin_of(org_b), held.id)

    # The account of a disconnected integration is free (Q-423); the disconnected one keeps it.
    taken = new_integration(org_a, "Cuenta A", account="X")
    assert (stored(taken).account_id, stored(held).account_id) == ("X", "X")


def test_RN_INT_24_disconnect_locks_the_integration_for_update() -> None:
    """``FOR UPDATE``, which conflicts with a new charge's ``FOR KEY SHARE`` (design.md §4.5)."""
    organization = new_org("A")
    integration = new_integration(organization)

    with CaptureQueriesContext(connection) as captured:
        scoped(disconnect_integration, admin_of(organization), integration.id)

    locks = [
        query["sql"]
        for query in captured.captured_queries
        if 'FROM "integrations_integration"' in query["sql"] and "FOR " in query["sql"]
    ]
    assert len(locks) == 1
    assert locks[0].endswith("FOR UPDATE")


# --- Rejections ---


@override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=f"{THIS_MODULE}.PendingChargesFake")
def test_AC_INT_33_disconnect_with_pending_charges_is_rejected(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization)
    before = stored(integration)
    set_before = credential_sets(integration).get()

    with pytest.raises(PendingCharges) as raised:
        scoped(disconnect_integration, admin_of(organization), integration.id)

    assert raised.value.status_code == 409
    assert raised.value.get_codes() == "pending_charges"
    after = stored(integration)
    assert (after.status, after.deactivated_at, after.disconnected_at) == ("active", None, None)
    assert (after.connection_status, after.account_id) == (before.connection_status, "X")
    set_after = credential_sets(integration).get()
    assert (set_after.pk, set_after.version) == (set_before.pk, set_before.version)
    assert recorded.events == []


@override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=f"{THIS_MODULE}.NotABoolPort")
def test_RN_INT_24_port_answer_that_is_not_a_bool_changes_nothing(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = new_integration(organization)

    with pytest.raises(TypeError):
        scoped(disconnect_integration, admin_of(organization), integration.id)

    assert stored(integration).status == "active"
    assert credential_sets(integration).exists()
    assert recorded.events == []


def test_AC_INT_25_disconnect_disconnected_is_rejected(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, account="X", **DISCONNECTED)
    before = stored(integration)

    with pytest.raises(InvalidTransition) as raised:
        scoped(disconnect_integration, admin_of(organization), integration.id)

    assert raised.value.get_codes() == "invalid_transition"
    assert raised.value.__context__ is None
    after = stored(integration)
    assert (after.status, after.disconnected_at) == ("disconnected", before.disconnected_at)
    [event] = recorded.events
    assert event.action == "transition.rejected"
    assert event.metadata == {
        "entity": "integration",
        "entity_id": str(integration.pk),
        "integration_id": str(integration.pk),
        "status": "disconnected",
        "event": "disconnect",
    }


def test_RN_INT_15_suspended_organization_rejects_disconnect(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization)
    ctx = admin_of(organization)  # resolved while active
    set_status(organization, OrgStatus.SUSPENDED)

    with pytest.raises(OrganizationSuspended):
        scoped(disconnect_integration, ctx, integration.id)

    assert stored(integration).status == "active"
    assert credential_sets(integration).exists()
    assert recorded.events == []


def test_RN_INT_09_disconnect_of_another_organization_is_not_found(
    recorded: RecordingSink,
) -> None:
    org_a, org_b = new_org("A"), new_org("B")
    of_b = new_integration(org_b)

    with pytest.raises(NotFound) as raised:
        scoped(disconnect_integration, admin_of(org_a), of_b.id)
    with pytest.raises(NotFound) as unknown:
        scoped(disconnect_integration, admin_of(org_a), uuid.uuid4())

    assert raised.value.detail == unknown.value.detail
    assert stored(of_b).status == "active"
    assert credential_sets(of_b).exists()
    assert recorded.events == []


def test_RN_INT_17_disconnect_registers_its_trigger() -> None:
    assert AUDIT_TRIGGERS["integration.disconnected"] is disconnect_integration  # type: ignore[index]


# --- The port and its check ---


def test_RN_INT_24_port_check_fails_without_charges_port(charges_installed: None) -> None:
    assert checks.check_pending_charges_port in registry.get_checks()

    [error] = checks.check_pending_charges_port(None)
    assert error.id == "integrations.E001"
    assert "INTEGRATIONS_PENDING_CHARGES_PORT" in error.msg
    # Fail closed also where checks never run (gunicorn, Celery): the port is not handed out.
    with pytest.raises(ImproperlyConfigured):
        ports.get_pending_charges_port()

    with override_settings(INTEGRATIONS_PENDING_CHARGES_PORT=f"{THIS_MODULE}.OwnChargesPort"):
        assert checks.check_pending_charges_port(None) == []
        assert isinstance(ports.get_pending_charges_port(), OwnChargesPort)


def test_RN_INT_24_no_charges_module_until_spec_06() -> None:
    assert checks.check_pending_charges_port(None) == []
    port = ports.get_pending_charges_port()
    assert isinstance(port, ports.NoChargesModule)
    assert port.has_pending_charges(system_ctx(uuid.uuid4()), uuid.uuid4()) is False
