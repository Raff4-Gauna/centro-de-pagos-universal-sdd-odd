"""The representation of a link and the filters of its listing (design.md §6.1, §6.5).

``BranchLink`` is the same for every role (design.md §6.5: a link is not a credential): ``{id,
branch_id, integration_id, store_ref, store_origin, data{}, is_active, deactivated_at, created_at,
allowed_actions[]}``. ``branch_link_view(link, ctx)`` builds it; ``allowed_actions`` are the
lifecycle actions on that link that the matrix lets through now (``authz.checks.allowed_actions``:
role and suspension, RN-INT-25) *and* that its state allows: ``branch_link.deactivate`` on an active
one, ``branch_link.reactivate`` on an inactive one. An ``operator`` or a ``viewer`` gets none. The
UI never decides permissions (design.md §3.9).

``BranchLinkListQuerySerializer`` reads ``?branch_id``, ``?integration_id`` and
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
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.models import BranchLink
from apps.integrations.models.branch_link import StoreOrigin
from apps.tenancy.api.serializers.branches import IS_ACTIVE_CHOICES

_DEACTIVATE, _REACTIVATE = (
    IntegrationsAction.BRANCH_LINK_DEACTIVATE,
    IntegrationsAction.BRANCH_LINK_REACTIVATE,
)


@dataclass(frozen=True, slots=True)
class BranchLinkView:
    id: uuid.UUID
    branch_id: uuid.UUID
    integration_id: uuid.UUID
    store_ref: str
    store_origin: str
    data: dict[str, Any]
    is_active: bool
    deactivated_at: datetime | None
    created_at: datetime
    allowed_actions: list[str]


def branch_link_view(link: BranchLink, ctx: TenantContext) -> BranchLinkView:
    lifecycle = _DEACTIVATE if link.is_active else _REACTIVATE
    return BranchLinkView(
        id=link.id,
        branch_id=link.branch_id,
        integration_id=link.integration_id,
        store_ref=link.store_ref,
        store_origin=link.store_origin,
        data=dict(link.data),
        is_active=link.is_active,
        deactivated_at=link.deactivated_at,
        created_at=link.created_at,
        allowed_actions=allowed_actions(ctx, [INTEGRATIONS_ACTIONS[lifecycle]]),
    )


# One link of a Branch of the active organization with one of its integrations. store_ref is the
# opaque reference to the provider's counterpart (in Mercado Pago, the Store), empty when none.
class BranchLinkSerializer(serializers.Serializer[BranchLinkView]):
    id = serializers.UUIDField(read_only=True)
    branch_id = serializers.UUIDField(read_only=True)
    integration_id = serializers.UUIDField(read_only=True)
    store_ref = serializers.CharField(
        read_only=True, help_text="Referencia del Store del proveedor; vacía si no tiene."
    )
    store_origin = serializers.ChoiceField(
        choices=[origin.value for origin in StoreOrigin], read_only=True
    )
    # The metaclass pops declared fields from the class, so ``Serializer.data`` stays the property;
    # only the type checker sees the name clash.
    data = serializers.DictField(  # type: ignore[assignment]
        read_only=True, help_text="Datos del vínculo que declara el esquema del proveedor."
    )
    is_active = serializers.BooleanField(read_only=True)
    deactivated_at = serializers.DateTimeField(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)
    allowed_actions = serializers.ListField(
        child=serializers.CharField(),
        read_only=True,
        help_text="Acciones sobre el vínculo que el rol y su estado permiten ahora.",
    )

    class Meta:
        ref_name = "BranchLink"


# The filters of GET /api/branch-links/; a Branch or an integration of another organization is 404.
class BranchLinkListQuerySerializer(serializers.Serializer[dict[str, Any]]):
    branch_id = serializers.UUIDField(
        required=False, help_text="Solo los vínculos de esa sucursal de la organización activa."
    )
    integration_id = serializers.UUIDField(
        required=False, help_text="Solo los vínculos de esa integración de la organización activa."
    )
    is_active = serializers.ChoiceField(
        choices=sorted(IS_ACTIVE_CHOICES),
        required=False,
        help_text="true: solo los activos · false: solo los inactivos · sin el parámetro: todos.",
    )

    def filters(self) -> dict[str, Any]:
        data = self.validated_data
        is_active = data.get("is_active")
        return {
            "branch_id": data.get("branch_id"),
            "integration_id": data.get("integration_id"),
            "is_active": None if is_active is None else IS_ACTIVE_CHOICES[is_active],
        }
