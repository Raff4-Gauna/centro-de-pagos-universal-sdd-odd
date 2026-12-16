"""The representation of a cash register and the filters of its listing (design.md §6.1, §6.5).

``CashRegister`` is the same for every role: ``{id, branch_id, integration_id, name, provider_ref,
origin, is_active, is_usable, deactivated_at, created_at, allowed_actions[]}``.
``cash_register_view(register, ctx)`` builds it from a register of ``selectors/cash_registers.py``:

- ``is_usable`` is the backend's answer to "does it admit a new charge over its integration"
  (RN-INT-26, ``selectors/usability.py``): the UI never decides it (design.md §6.5).
- ``allowed_actions`` are the actions on that register that the matrix lets through now
  (``authz.checks.allowed_actions``: role and suspension, RN-INT-25) *and* that its state allows:
  ``cash_register.update`` in either state (spec §10 restricts only activity, like a ``Branch``),
  plus ``cash_register.deactivate`` on an active one or ``cash_register.reactivate`` on an inactive
  one. An ``operator`` or a ``viewer`` gets none. The routes of those actions arrive with T-INT-19.

``CashRegisterListQuerySerializer`` reads ``?branch_id``, ``?integration_id`` and
``?is_active=true|false``; a value that is not a UUID is ``400 validation_error`` on its parameter.

Comments instead of docstrings on the classes: drf-spectacular would publish a docstring as the
component's description.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from rest_framework import serializers

from apps.common.authz.checks import allowed_actions
from apps.common.tenancy.context import TenantContext
from apps.integrations.api.serializers.branch_links import BranchLinkIdsSerializer
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.models import CashRegister
from apps.integrations.models.cash_register import (
    NAME_MAX_LENGTH,
    PROVIDER_REF_MAX_LENGTH,
    CashRegisterOrigin,
)
from apps.integrations.selectors.usability import is_usable
from apps.integrations.services.create_cash_register import RegisterMode
from apps.tenancy.api.serializers.branches import IS_ACTIVE_CHOICES

_A = IntegrationsAction
_ON_ACTIVE = (_A.CASH_REGISTER_UPDATE, _A.CASH_REGISTER_DEACTIVATE)
_ON_INACTIVE = (_A.CASH_REGISTER_UPDATE, _A.CASH_REGISTER_REACTIVATE)


@dataclass(frozen=True, slots=True)
class CashRegisterView:
    id: uuid.UUID
    branch_id: uuid.UUID
    integration_id: uuid.UUID
    name: str
    provider_ref: str
    origin: str
    is_active: bool
    is_usable: bool
    deactivated_at: datetime | None
    created_at: datetime
    allowed_actions: list[str]


def cash_register_view(register: CashRegister, ctx: TenantContext) -> CashRegisterView:
    lifecycle = _ON_ACTIVE if register.is_active else _ON_INACTIVE
    return CashRegisterView(
        id=register.id,
        branch_id=register.branch_id,
        integration_id=register.integration_id,
        name=register.name,
        provider_ref=register.provider_ref,
        origin=register.origin,
        is_active=register.is_active,
        is_usable=is_usable(register),
        deactivated_at=register.deactivated_at,
        created_at=register.created_at,
        allowed_actions=allowed_actions(
            ctx, [INTEGRATIONS_ACTIONS[action] for action in lifecycle]
        ),
    )


# One cash register of a Branch of the active organization over one of its integrations.
# provider_ref is the opaque reference to the provider's point of sale (in Mercado Pago, the POS).
class CashRegisterSerializer(serializers.Serializer[CashRegisterView]):
    id = serializers.UUIDField(read_only=True)
    branch_id = serializers.UUIDField(read_only=True)
    integration_id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    provider_ref = serializers.CharField(
        read_only=True, help_text="Referencia del punto de venta del proveedor."
    )
    origin = serializers.ChoiceField(
        choices=[origin.value for origin in CashRegisterOrigin], read_only=True
    )
    is_active = serializers.BooleanField(read_only=True)
    is_usable = serializers.BooleanField(
        read_only=True,
        help_text=(
            "Si admite cobros nuevos: la caja, su sucursal, el vínculo de la sucursal con la "
            "integración y la integración están activos. Lo decide el backend."
        ),
    )
    deactivated_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)
    allowed_actions = serializers.ListField(
        child=serializers.CharField(),
        read_only=True,
        help_text="Acciones sobre la caja que el rol y su estado permiten ahora.",
    )

    class Meta:
        ref_name = "CashRegister"


# The body of POST /api/cash-registers/, for the contract: the service validates all but the ids.
class CashRegisterCreateSerializer(BranchLinkIdsSerializer):
    name = serializers.CharField(max_length=NAME_MAX_LENGTH)
    mode = serializers.ChoiceField(
        choices=[mode.value for mode in RegisterMode],
        help_text=(
            "De dónde sale el punto de venta. Si el proveedor los administra: create (se crea) o "
            "import (uno que ya existe en el Store del vínculo). Si no: manual (se escribe)."
        ),
    )
    provider_ref = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=PROVIDER_REF_MAX_LENGTH,
        help_text="Obligatoria con import y manual; con create no se acepta.",
    )

    class Meta:
        ref_name = "CashRegisterCreate"


# The filters of GET /api/cash-registers/; a Branch or an integration of another org is 404.
class CashRegisterListQuerySerializer(serializers.Serializer[dict[str, Any]]):
    branch_id = serializers.UUIDField(
        required=False, help_text="Solo las cajas de esa sucursal de la organización activa."
    )
    integration_id = serializers.UUIDField(
        required=False, help_text="Solo las cajas de esa integración de la organización activa."
    )
    is_active = serializers.ChoiceField(
        choices=sorted(IS_ACTIVE_CHOICES),
        required=False,
        help_text="true: solo las activas · false: solo las inactivas · sin el parámetro: todas.",
    )

    def filters(self) -> dict[str, Any]:
        data = self.validated_data
        is_active = data.get("is_active")
        return {
            "branch_id": data.get("branch_id"),
            "integration_id": data.get("integration_id"),
            "is_active": None if is_active is None else IS_ACTIVE_CHOICES[is_active],
        }
