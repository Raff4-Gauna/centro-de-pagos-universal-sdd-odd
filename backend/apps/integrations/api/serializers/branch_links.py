"""The representation of a link and the filters of its listing (design.md §6.1, §6.5).

``BranchLink`` is the same for every role (design.md §6.5: a link is not a credential): ``{id,
branch_id, integration_id, store_ref, store_origin, data{}, is_active, deactivated_at, created_at,
allowed_actions[]}``. ``branch_link_view(link, ctx)`` builds it; ``allowed_actions`` are the
lifecycle actions on that link that the matrix lets through now (``authz.checks.allowed_actions``:
role and suspension, RN-INT-25) *and* that its state allows: ``branch_link.deactivate`` on an active
one, ``branch_link.reactivate`` on an inactive one. An ``operator`` or a ``viewer`` gets none. The
UI never decides permissions (design.md §3.9).

``data`` comes carried to the adapter's current schema version (``domain/field_data.py``,
RN-INT-28, design.md §12.8), in memory: reading never writes. Data that can't be carried logs
``integrations.field_data_outdated`` (ERROR, ``operation=read_detail``, its ``branch_link_id``) and
shows only the fields the current schema declares non-secret (``declared_only``), as the detail of
an integration (AC-INT-49). Out of the registry there is no schema: it is shown as stored
(Q-422 a)).

``BranchLinkIdsSerializer`` reads the two ids of a create; the rest of that body is checked by
``services/create_branch_link.py`` and ``BranchLinkCreateSerializer`` is its contract.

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
from apps.common.logging import get_logger
from apps.common.tenancy.context import TenantContext
from apps.integrations.domain.field_data import FieldDataOutdated, current_section, declared_only
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.engine import FieldSection, ProviderNotRegistered, get_registry
from apps.integrations.models import BranchLink
from apps.integrations.models.branch_link import STORE_REF_MAX_LENGTH, StoreOrigin
from apps.integrations.services.create_branch_link import StoreMode
from apps.integrations.services.resolve_context import FIELD_DATA_OUTDATED_EVENT, READ_DETAIL
from apps.tenancy.api.serializers.branches import IS_ACTIVE_CHOICES

_DEACTIVATE, _REACTIVATE = (
    IntegrationsAction.BRANCH_LINK_DEACTIVATE,
    IntegrationsAction.BRANCH_LINK_REACTIVATE,
)
_SECTION = FieldSection.BRANCH_LINK

logger = get_logger(__name__)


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
        data=_data(link),
        is_active=link.is_active,
        deactivated_at=link.deactivated_at,
        created_at=link.created_at,
        allowed_actions=allowed_actions(ctx, [INTEGRATIONS_ACTIONS[lifecycle]]),
    )


def _data(link: BranchLink) -> dict[str, Any]:
    """The link's data as the current schema reads it (design.md §12.3, §12.8)."""
    provider_code = link.integration.provider_code
    try:
        adapter_cls = get_registry().get(provider_code)
    except ProviderNotRegistered:
        return dict(link.data)
    version = link.field_schema_version
    try:
        return current_section(adapter_cls, _SECTION, link.data, stored_version=version)
    except FieldDataOutdated as error:
        logger.error(
            FIELD_DATA_OUTDATED_EVENT,
            branch_link_id=str(link.pk),
            provider_code=provider_code,
            section=_SECTION.value,
            from_version=error.from_version,
            to_version=error.to_version,
            stored_version=version,
            kind=error.kind,
            operation=READ_DETAIL,
        )
    return declared_only(adapter_cls, _SECTION, link.data)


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


# The ids of POST /api/branch-links/ and POST /api/cash-registers/; one of another organization is
# 404, not an error of the field.
class BranchLinkIdsSerializer(serializers.Serializer[dict[str, Any]]):
    branch_id = serializers.UUIDField(help_text="Una sucursal activa de la organización activa.")
    integration_id = serializers.UUIDField(
        help_text="Una integración activa de la organización activa."
    )


# The body of POST /api/branch-links/, for the contract: the service validates the rest.
class BranchLinkCreateSerializer(BranchLinkIdsSerializer):
    store_mode = serializers.ChoiceField(
        choices=[mode.value for mode in StoreMode],
        help_text=(
            "De dónde sale la referencia al Store. Si el proveedor administra Stores: create (se "
            "crea) o import (uno que ya existe). Si no: manual (se escribe) o none (sin ella)."
        ),
    )
    store_ref = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        max_length=STORE_REF_MAX_LENGTH,
        help_text="Obligatoria con import y manual; con create y none no se acepta.",
    )
    data = serializers.DictField(  # type: ignore[assignment]
        required=False, help_text="Datos del vínculo que declara el esquema del proveedor."
    )

    class Meta:
        ref_name = "BranchLinkCreate"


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
