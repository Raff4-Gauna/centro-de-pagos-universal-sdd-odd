"""The permission matrix of SPEC-04 (spec §4, RN-INT-08, RN-INT-25, design.md §3.5). No database.

``ACTIVE`` and ``SUSPENDED`` transcribe the table of ``spec.sdd.md`` 1.0.0 §4 cell by cell, one
row per ``IntegrationsAction`` (the spec row each comes from is in its comment), and they are
compared with what ``require()`` decides: a change in the spec forces a change here (C-12).

- Columns: owner, admin, operator, viewer and the ERP (API key). The ERP cells the spec leaves to
  Q-420 are denied until SPEC-11 (``api_key_scope=None``); the platform operator has no membership
  and never reaches the matrix (RN-TEN-20).
- ``suspended`` (spec §4, last paragraph, and SPEC-02 §4.1): reads the same; every write of the
  table refused with ``organization_suspended``; the connection test too (Q-417 a)).
- ``integration.provider_lookup`` (the Stores and POS of the provider, design.md §3.5) has no row
  of its own in §4: AC-INT-11 denies it to ``operator`` and ``viewer``.
"""

from __future__ import annotations

import uuid

import pytest

from apps.common.authz.actions import ActionKind
from apps.common.authz.checks import allowed_actions, require
from apps.common.authz.roles import Role
from apps.common.tenancy.context import (
    Actor,
    ApiKeyActor,
    OrgStatus,
    SystemActor,
    SystemReason,
    TenantContext,
    UserActor,
)
from apps.common.tenancy.errors import Forbidden, OrganizationSuspended
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction

Y, N = "ok", "forbidden"
S = "organization_suspended"
ROLES = (Role.OWNER, Role.ADMIN, Role.OPERATOR, Role.VIEWER)
# Every scope an ERP key could have: none opens anything until SPEC-11 (Q-420).
ERP_SCOPES = frozenset({"integrations:read", "cash_registers:read", "branch_links:read"})

# spec.sdd.md 1.0.0 §4, organization active:                       owner admin operator viewer ERP
ACTIVE: dict[str, tuple[str, str, str, str, str]] = {
    "integration_provider.list": (Y, Y, N, N, N),  # Ver catálogo de proveedores y formularios
    "integration.read": (Y, Y, Y, Y, N),  # Ver integraciones (resumen); ERP: Q-420
    "integration.read_detail": (Y, Y, N, N, N),  # Ver campos no secretos / "configurado"
    "integration.capabilities": (Y, Y, Y, Y, N),  # Ver capacidades; ERP: Q-420
    "integration.create": (Y, Y, N, N, N),  # Crear integración
    "integration.update": (Y, Y, N, N, N),  # Editar datos no secretos
    "integration.replace_credentials": (Y, Y, N, N, N),  # Reemplazar credenciales
    "integration.test_connection": (Y, Y, N, N, N),  # Probar conexión
    "integration.deactivate": (Y, Y, N, N, N),  # Desactivar integración
    "integration.reactivate": (Y, Y, N, N, N),  # Reactivar integración
    "integration.disconnect": (Y, Y, N, N, N),  # Desconectar integración
    "integration.regenerate_webhook_key": (Y, Y, N, N, N),  # Ver y regenerar el identificador
    "integration.provider_lookup": (Y, Y, N, N, N),  # Stores y POS del proveedor (AC-INT-11)
    "branch_link.read": (Y, Y, Y, Y, N),  # Ver Cajas y vínculos; ERP: Q-420
    "branch_link.create": (Y, Y, N, N, N),  # Crear vínculo
    "branch_link.deactivate": (Y, Y, N, N, N),  # Desactivar vínculo
    "branch_link.reactivate": (Y, Y, N, N, N),  # Reactivar vínculo (Q-429)
    "cash_register.read": (Y, Y, Y, Y, N),  # Ver Cajas y vínculos; ERP: Q-420
    "cash_register.create": (Y, Y, N, N, N),  # Crear Caja
    "cash_register.update": (Y, Y, N, N, N),  # Editar Caja
    "cash_register.deactivate": (Y, Y, N, N, N),  # Desactivar Caja
    "cash_register.reactivate": (Y, Y, N, N, N),  # Reactivar Caja
}

# spec.sdd.md 1.0.0 §4, organization suspended:                    owner admin operator viewer ERP
SUSPENDED: dict[str, tuple[str, str, str, str, str]] = {
    "integration_provider.list": (Y, Y, N, N, N),
    "integration.read": (Y, Y, Y, Y, N),
    "integration.read_detail": (Y, Y, N, N, N),
    "integration.capabilities": (Y, Y, Y, Y, N),
    "integration.create": (S, S, N, N, N),
    "integration.update": (S, S, N, N, N),
    "integration.replace_credentials": (S, S, N, N, N),
    "integration.test_connection": (S, S, N, N, N),  # Q-417 a): a write
    "integration.deactivate": (S, S, N, N, N),
    "integration.reactivate": (S, S, N, N, N),
    "integration.disconnect": (S, S, N, N, N),  # AC-INT-17
    "integration.regenerate_webhook_key": (S, S, N, N, N),
    "integration.provider_lookup": (Y, Y, N, N, N),
    "branch_link.read": (Y, Y, Y, Y, N),
    "branch_link.create": (S, S, N, N, N),
    "branch_link.deactivate": (S, S, N, N, N),
    "branch_link.reactivate": (S, S, N, N, N),
    "cash_register.read": (Y, Y, Y, Y, N),
    "cash_register.create": (S, S, N, N, N),
    "cash_register.update": (S, S, N, N, N),
    "cash_register.deactivate": (S, S, N, N, N),
    "cash_register.reactivate": (S, S, N, N, N),
}

# AC-INT-11: what operator and viewer may not do to an integration (403, nothing changes).
INTEGRATION_WRITES = (
    "integration.create",
    "integration.update",
    "integration.replace_credentials",
    "integration.test_connection",
    "integration.deactivate",
    "integration.reactivate",
    "integration.disconnect",
    "integration.regenerate_webhook_key",
    "integration_provider.list",
    "integration.provider_lookup",
)
# AC-INT-21: registers and links.
LINK_AND_REGISTER_READS = ("branch_link.read", "cash_register.read")
LINK_AND_REGISTER_WRITES = (
    "cash_register.create",
    "cash_register.update",
    "cash_register.deactivate",
    "cash_register.reactivate",
    "branch_link.create",
    "branch_link.deactivate",
    "branch_link.reactivate",
)


def context(actor: Actor, status: OrgStatus = OrgStatus.ACTIVE) -> TenantContext:
    return TenantContext(organization_id=uuid.uuid4(), organization_status=status, actor=actor)


def user(role: Role) -> UserActor:
    return UserActor(user_id=uuid.uuid4(), membership_id=uuid.uuid4(), role=role)


def erp() -> ApiKeyActor:
    return ApiKeyActor(key_id=uuid.uuid4(), scopes=ERP_SCOPES)


def outcome(ctx: TenantContext, action: str) -> str:
    try:
        require(ctx, INTEGRATIONS_ACTIONS[IntegrationsAction(action)])
    except (Forbidden, OrganizationSuspended) as error:
        return str(error.get_codes())
    return Y


CASES = [
    pytest.param(status, action, actor, row[column], id=f"{status}-{action}-{actor}")
    for status, table in ((OrgStatus.ACTIVE, ACTIVE), (OrgStatus.SUSPENDED, SUSPENDED))
    for action, row in table.items()
    for column, actor in enumerate((*ROLES, "erp"))
]


@pytest.mark.parametrize(("status", "action", "actor", "expected"), CASES)
def test_RN_INT_08_matrix_equals_spec_cell_by_cell(
    status: OrgStatus, action: str, actor: Role | str, expected: str
) -> None:
    who = erp() if actor == "erp" else user(Role(actor))

    assert outcome(context(who, status), action) == expected


@pytest.mark.parametrize("status", [OrgStatus.ACTIVE, OrgStatus.SUSPENDED])
@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
@pytest.mark.parametrize("action", INTEGRATION_WRITES)
def test_AC_INT_11_operator_viewer_denied_integration_writes(
    action: str, role: Role, status: OrgStatus
) -> None:
    with pytest.raises(Forbidden) as denied:
        require(context(user(role), status), INTEGRATIONS_ACTIONS[IntegrationsAction(action)])

    assert denied.value.status_code == 403
    assert denied.value.get_codes() == "forbidden"


@pytest.mark.parametrize("status", [OrgStatus.ACTIVE, OrgStatus.SUSPENDED])
@pytest.mark.parametrize("role", ROLES)
def test_AC_INT_21_links_and_cash_registers_matrix(role: Role, status: OrgStatus) -> None:
    ctx = context(user(role), status)
    manager = role in (Role.OWNER, Role.ADMIN)
    write_outcome = (S if status is OrgStatus.SUSPENDED else Y) if manager else N

    for action in LINK_AND_REGISTER_READS:
        assert outcome(ctx, action) == Y
    for action in LINK_AND_REGISTER_WRITES:
        assert outcome(ctx, action) == write_outcome
        table = SUSPENDED if status is OrgStatus.SUSPENDED else ACTIVE
        assert outcome(ctx, action) == table[action][ROLES.index(role)]


def test_RN_INT_08_actions_enum_equals_specs() -> None:
    assert set(IntegrationsAction) == set(INTEGRATIONS_ACTIONS)
    assert {action.value for action in IntegrationsAction} == set(ACTIVE) == set(SUSPENDED)
    for action, spec in INTEGRATIONS_ACTIONS.items():
        assert spec.name == action.value
        assert spec.api_key_scope is None  # Q-420
    # Q-417 a) and AC-INT-17: neither is a reduction of access.
    for action in (
        IntegrationsAction.INTEGRATION_TEST_CONNECTION,
        IntegrationsAction.INTEGRATION_DISCONNECT,
    ):
        assert INTEGRATIONS_ACTIONS[action].kind is ActionKind.WRITE


def test_RN_INT_08_matrix_is_read_only() -> None:
    with pytest.raises(TypeError):
        INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_READ] = INTEGRATIONS_ACTIONS[  # type: ignore[index]
            IntegrationsAction.INTEGRATION_CREATE
        ]


@pytest.mark.parametrize("action", ACTIVE)
def test_RN_INT_08_a_system_actor_is_denied_every_action(action: str) -> None:
    # Processes without a user never go through the matrix (SPEC-02 design.md §3.6).
    assert outcome(context(SystemActor(reason=SystemReason.CELERY)), action) == N


def test_RN_INT_08_allowed_actions_of_each_role() -> None:
    specs = INTEGRATIONS_ACTIONS.values()
    reads = [
        "integration.read",
        "integration.capabilities",
        "branch_link.read",
        "cash_register.read",
    ]

    for role in (Role.OPERATOR, Role.VIEWER):
        assert allowed_actions(context(user(role)), specs) == reads
    for role in (Role.OWNER, Role.ADMIN):
        assert allowed_actions(context(user(role)), specs) == list(ACTIVE)
    assert allowed_actions(context(erp()), specs) == []
