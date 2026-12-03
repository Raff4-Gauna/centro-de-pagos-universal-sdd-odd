"""Deactivate and reactivate an integration (``services/integration_lifecycle.py``; T-INT-10).

On the real database: spec §10 through ``decide_integration_event``, the name free among the
active ones decided by its constraint (Q-426), deactivating keeps the credential set, the account,
the links and the registers (RN-INT-14, AC-INT-38), the suspended organization refuses both
(RN-INT-15), and ``transition.rejected`` is emitted after the transaction with the integration's id
(RN-INT-18, design.md §6.4). Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.domain.credential_cipher import seal
from apps.integrations.errors import InvalidTransition
from apps.integrations.keyring import get_keyring
from apps.integrations.models import BranchLink, CashRegister, CredentialSet, Integration
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.integration_lifecycle import (
    deactivate_integration,
    reactivate_integration,
)
from apps.tenancy.models import Branch, Organization
from tests.tenancy.locking import PLATFORM, add_member, new_org, set_status, system_ctx, user_ctx

pytestmark = pytest.mark.django_db

NOW = timezone.now()
INACTIVE: dict[str, Any] = {"status": "inactive", "deactivated_at": NOW}
DISCONNECTED: dict[str, Any] = {
    "status": "disconnected",
    "deactivated_at": NOW,
    "disconnected_at": NOW,
}


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


def admin_of(organization: Organization) -> TenantContext:
    return user_ctx(add_member(organization, f"admin-{uuid.uuid4().hex[:8]}", Role.ADMIN))


def new_integration(
    organization: Organization, name: str = "Cuenta 1", *, account: str | None = "X", **fields: Any
) -> Integration:
    member = add_member(organization, f"owner-{uuid.uuid4().hex[:8]}", Role.OWNER)
    ctx = system_ctx(organization.id)
    # A disconnected one keeps its account but is back to unverified (Q-425, Q-427).
    connection: dict[str, Any] = {"account_id": account} if account else {}
    if account and fields.get("status") != "disconnected":
        connection["connection_status"] = "connected"
    with tenant_scope(ctx), transaction.atomic():
        integration = Integration.objects.for_tenant(ctx).create(
            provider_code="fake",
            name=name,
            environment="test",
            created_by_id=member.user_id,
            **{**connection, **fields},
        )
        if integration.status != "disconnected":
            sealed = seal(
                get_keyring(), organization.id, integration.id, {"token": "fake-secret-1"}
            )
            CredentialSet.objects.for_tenant(ctx).create(
                integration=integration,
                version=1,
                key_id=sealed.key_id,
                format_version=sealed.format_version,
                ciphertext=sealed.blob,
                secret_field_names=["token"],
                credentials_updated_at=NOW,
                updated_by_id=member.user_id,
            )
    return integration


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def scoped(operation: Any, ctx: TenantContext, integration_id: uuid.UUID) -> Integration:
    """As a request runs it: under the tenant the middleware sets (SPEC-02 design.md §3.1)."""
    with tenant_scope(ctx):
        return operation(ctx, integration_id)


def actions(sink: RecordingSink) -> list[str]:
    return [event.action for event in sink.events]


# --- Happy paths ---


def test_RN_INT_14_deactivate_keeps_credentials_links_and_registers(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = new_integration(organization)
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
    set_before = CredentialSet.objects.unscoped(PLATFORM).get(integration=integration)

    result = scoped(deactivate_integration, admin_of(organization), integration.id)

    after = stored(integration)
    assert (result.status, after.status) == ("inactive", "inactive")
    assert after.deactivated_at is not None
    assert (after.account_id, after.connection_status) == ("X", "connected")
    set_after = CredentialSet.objects.unscoped(PLATFORM).get(integration=integration)
    assert (set_after.version, bytes(set_after.ciphertext)) == (1, bytes(set_before.ciphertext))
    assert BranchLink.objects.unscoped(PLATFORM).get(pk=link.pk).is_active is True
    assert CashRegister.objects.unscoped(PLATFORM).get(pk=register.pk).is_active is True
    [event] = recorded.events
    assert event.action == "integration.deactivated"
    assert event.metadata == {"integration_id": str(integration.pk)}


def test_RN_INT_18_reactivate_inactive_with_credentials(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization, **INACTIVE)

    scoped(reactivate_integration, admin_of(organization), integration.id)

    after = stored(integration)
    assert (after.status, after.deactivated_at) == ("active", None)
    [event] = recorded.events
    assert event.action == "integration.reactivated"
    assert event.metadata == {"integration_id": str(integration.pk), "with_new_credentials": False}


# --- Rejections ---


def test_AC_INT_25_reactivate_active_is_rejected_and_audited(recorded: RecordingSink) -> None:
    organization = new_org("A")
    integration = new_integration(organization)

    with pytest.raises(InvalidTransition) as raised:
        scoped(reactivate_integration, admin_of(organization), integration.id)

    assert raised.value.get_codes() == "invalid_transition"
    assert raised.value.__context__ is None
    assert stored(integration).status == "active"
    [event] = recorded.events
    assert event.action == "transition.rejected"
    assert event.metadata == {
        "entity": "integration",
        "entity_id": str(integration.pk),
        "integration_id": str(integration.pk),
        "status": "active",
        "event": "reactivate",
    }


@pytest.mark.parametrize("state", [INACTIVE, DISCONNECTED], ids=["inactive", "disconnected"])
def test_AC_INT_25_deactivate_inactive_is_rejected(
    state: dict[str, Any], recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = new_integration(organization, **state)
    before = stored(integration)

    with pytest.raises(InvalidTransition):
        scoped(deactivate_integration, admin_of(organization), integration.id)

    after = stored(integration)
    assert (after.status, after.deactivated_at) == (before.status, before.deactivated_at)
    assert actions(recorded) == ["transition.rejected"]
    assert recorded.events[0].metadata["status"] == state["status"]
    assert recorded.events[0].metadata["event"] == "deactivate"


def test_AC_INT_28_reactivate_with_taken_name_is_rejected(recorded: RecordingSink) -> None:
    organization = new_org("A")
    first = new_integration(organization, "Cuenta 1", account="X", **INACTIVE)
    new_integration(organization, "cuenta 1", account="Y")  # an active one took the name

    with pytest.raises(ValidationError) as raised:
        scoped(reactivate_integration, admin_of(organization), first.id)

    assert raised.value.get_codes() == {"name": ["taken"]}
    assert raised.value.__context__ is None
    after = stored(first)
    assert (after.status, after.deactivated_at) == ("inactive", first.deactivated_at)
    assert recorded.events == []


def test_AC_INT_38_deactivated_keeps_account_reserved() -> None:
    org_a, org_b = new_org("A"), new_org("B")
    held = new_integration(org_b, account="X")
    scoped(deactivate_integration, admin_of(org_b), held.id)

    # The account of an inactive integration with credentials stays reserved (Q-423).
    with pytest.raises(IntegrityError) as raised:
        new_integration(org_a, "Cuenta A", account="X")
    assert raised.value.__cause__.diag.constraint_name == "integration_account_reserved"  # type: ignore[union-attr]


def test_AC_INT_33_reactivate_disconnected_without_set_requires_credentials(
    recorded: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = new_integration(organization, account="X", **DISCONNECTED)

    with pytest.raises(ValidationError) as raised:
        scoped(reactivate_integration, admin_of(organization), integration.id)

    assert raised.value.get_codes() == {"credentials": ["required"]}
    assert raised.value.__context__ is None
    after = stored(integration)
    assert (after.status, after.account_id) == ("disconnected", "X")
    assert not CredentialSet.objects.unscoped(PLATFORM).filter(integration=integration).exists()
    assert recorded.events == []  # a validation error, not a rejected transition


@pytest.mark.parametrize(
    ("operation", "state"),
    [(deactivate_integration, {}), (reactivate_integration, INACTIVE)],
    ids=["deactivate", "reactivate"],
)
def test_RN_INT_15_suspended_organization_rejects(
    operation: Any, state: dict[str, Any], recorded: RecordingSink
) -> None:
    organization = new_org("A")
    integration = new_integration(organization, **state)
    ctx = admin_of(organization)  # resolved while active
    set_status(organization, OrgStatus.SUSPENDED)
    before = stored(integration)

    with pytest.raises(OrganizationSuspended):
        scoped(operation, ctx, integration.id)

    after = stored(integration)
    assert (after.status, after.deactivated_at) == (before.status, before.deactivated_at)
    assert recorded.events == []


@pytest.mark.parametrize("operation", [deactivate_integration, reactivate_integration])
def test_RN_INT_09_another_organization_is_not_found(
    operation: Any, recorded: RecordingSink
) -> None:
    org_a, org_b = new_org("A"), new_org("B")
    of_b = new_integration(org_b, **INACTIVE)

    with pytest.raises(NotFound) as raised:
        scoped(operation, admin_of(org_a), of_b.id)
    with pytest.raises(NotFound) as unknown:
        scoped(operation, admin_of(org_a), uuid.uuid4())

    assert raised.value.detail == unknown.value.detail
    assert stored(of_b).status == "inactive"
    assert recorded.events == []


def test_RN_INT_17_lifecycle_services_register_their_triggers() -> None:
    assert AUDIT_TRIGGERS["integration.deactivated"] is deactivate_integration  # type: ignore[index]
    assert AUDIT_TRIGGERS["integration.reactivated"] is reactivate_integration  # type: ignore[index]
    assert AUDIT_TRIGGERS["transition.rejected"] is reactivate_integration  # type: ignore[index]
