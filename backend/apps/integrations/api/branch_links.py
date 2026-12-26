"""``/api/branch-links/``: the ``Branch`` ↔ integration links of the organization (RF-INT-10).

A ``TenantViewSet`` of SPEC-02: ``X-Organization-Id`` names the organization and the resolution
checks the membership and reads the role on every request. ``list`` and ``retrieve`` are
``branch_link.read``: every role, also with the organization suspended (RN-INT-25, AC-INT-21).

- ``GET /api/branch-links/`` lists active and inactive links alike, each with ``is_active``, or only
  those of ``?branch_id``, ``?integration_id`` and ``?is_active=true|false``; paginated as the other
  lists (``HubPageNumberPagination``). A filter that names a ``Branch`` or an integration of another
  organization is ``404 not_found``, the body of one that does not exist (design.md §6.1).
- ``GET /api/branch-links/{id}/``: one link, active or not. One of another organization and one
  that does not exist are the same ``404 not_found`` (RN-INT-09, AC-INT-20); the route uses the
  ``uuid`` converter (design.md §7), so an id that is not a UUID never reaches the view.

Each link is the representation of design.md §6.5 with its ``allowed_actions``
(``api/serializers/branch_links.py``).

- ``POST /api/branch-links/`` (T-INT-38, design.md §4.6): ``branch_link.create``, owner and admin,
  ``WRITE`` (``403``, AC-INT-21; ``409 organization_suspended``, AC-INT-17). The body is strict and
  only its two ids are read here; the rest, and the call to the provider that ``create`` and
  ``import`` need, is ``services/create_branch_link.py``. ``201 BranchLink``.

- ``POST /api/branch-links/{id}/deactivate/`` and ``/reactivate/`` (T-INT-17, design.md §4.6):
  ``branch_link.deactivate``/``reactivate``, owner and admin, ``WRITE`` (``403`` for operator and
  viewer, AC-INT-21; ``409 organization_suspended``, AC-INT-17). No body; ``200 BranchLink`` with
  the link as it stays, or ``409 invalid_transition`` when its state does not admit the action
  (``services/branch_links.py``). Neither calls the provider nor changes the registers.

- ``GET /api/branch-links/{id}/provider-pos/`` (``BranchLinkPosViewSet``, RN-INT-12; T-INT-40):
  ``integration.provider_lookup``, owner and admin, ``READ`` (``403``, AC-INT-11; a suspended
  organization keeps it). ``200 [{ref, name}]``, not paginated
  (``services/provider_lookup.py``). ``ProviderLookupThrottle`` counts it in the integration of the
  link, together with its ``provider-stores`` (Q-444 a)). It is not in ``allowed_actions``, which
  only name what changes the link.

Each action is mounted in ``urls.py`` with ``as_view({"post": ...})``, not with ``@action``: see
``api/integration_actions.py``.
"""

from __future__ import annotations

import uuid
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle

from apps.common.api.pagination import HubPageNumberPagination
from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    INTEGRATIONS_TAG,
    LOOKUP,
    NOT_FOUND,
    ORGANIZATION_REQUIRED,
    problem,
)
from apps.integrations.api.integration_actions import strict_body
from apps.integrations.api.serializers.branch_links import (
    BranchLinkCreateSerializer,
    BranchLinkIdsSerializer,
    BranchLinkListQuerySerializer,
    BranchLinkSerializer,
    branch_link_view,
)
from apps.integrations.api.serializers.provider_lookup import (
    FIELD_DATA_OUTDATED,
    LOOKUP_CONFLICT,
    LOOKUP_THROTTLED,
    PROVIDER_NOT_REGISTERED,
    PROVIDER_UNAVAILABLE,
    ProviderResourceSerializer,
)
from apps.integrations.api.throttling import ProviderLookupThrottle
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.selectors.branch_links import (
    BRANCH_LINK_NOT_FOUND,
    get_link,
    list_links,
)
from apps.integrations.services.branch_links import deactivate_link, reactivate_link
from apps.integrations.services.create_branch_link import create_branch_link
from apps.integrations.services.provider_lookup import list_provider_pos
from apps.tenancy.api.base import ORGANIZATION_BUSY_RESPONSE, TenantViewSet

BRANCH_LINK_ID = OpenApiParameter(
    name=LOOKUP, type=OpenApiTypes.UUID, location=OpenApiParameter.PATH, description="El vínculo."
)

_LIST_BAD_REQUEST = problem(
    "code: validation_error (branch_id o integration_id que no es un UUID, is_active que no es "
    "true ni false) · organization_required"
)
_FILTER_NOT_FOUND = problem(
    "code: not_found (la sucursal o la integración del filtro no existe o es de otra "
    "organización: el mismo cuerpo) · organization_not_found"
)
_FORBIDDEN = problem("code: forbidden (solo owner y admin desactivan o reactivan un vínculo)")
_CONFLICT = problem(
    "code: invalid_transition (desactivar uno inactivo o reactivar uno activo) · "
    "organization_suspended (la organización está suspendida)"
)
_CREATE_FIELDS = frozenset({"branch_id", "integration_id", "store_mode", "store_ref", "data"})
_CREATE_BAD_REQUEST = problem(
    "code: validation_error (unknown_field si el cuerpo trae otra clave; store_mode not_available "
    "si el proveedor no admite ese modo; store_ref invalid si no está entre los Stores de la "
    "cuenta; un dato inválido, nombrado como data.<campo>, nunca su valor) · organization_required"
)
_CREATE_FORBIDDEN = problem("code: forbidden (solo owner y admin crean un vínculo)")
_CREATE_NOT_FOUND = problem(
    "code: not_found (la sucursal o la integración no existe o es de otra organización: el mismo "
    "cuerpo) · organization_not_found"
)
_CREATE_CONFLICT = problem(
    "code: resource_inactive (con reason: integration_inactive o branch_inactive) · conflict (ya "
    "hay un vínculo de las dos, también inactivo, o el Store está en otro vínculo) · "
    f"{PROVIDER_NOT_REGISTERED} · capability_not_supported · {FIELD_DATA_OUTDATED}, en create o "
    "import · provider_rejected "
    "(con reason: auth_invalid, provider_validation, provider_rejected, provider_not_found o "
    "too_many_resources) · organization_suspended"
)
_LOOKUP_FORBIDDEN = problem("code: forbidden (solo owner y admin leen los POS del proveedor)")
_READ = INTEGRATIONS_ACTIONS[IntegrationsAction.BRANCH_LINK_READ]
_WRITE_RESPONSES = {
    200: BranchLinkSerializer,
    (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
    (403, PROBLEM_CONTENT_TYPE): _FORBIDDEN,
    (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
    (409, PROBLEM_CONTENT_TYPE): _CONFLICT,
    (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
}


def _link_id(view: TenantViewSet) -> uuid.UUID:
    """The id of the URL; the ``uuid`` converter already parsed it."""
    value = view.kwargs.get(LOOKUP)
    if not isinstance(value, uuid.UUID):  # a route mounted without the converter
        raise NotFound(BRANCH_LINK_NOT_FOUND)
    return value


class BranchLinkViewSet(TenantViewSet):
    serializer_class = BranchLinkSerializer
    pagination_class = HubPageNumberPagination
    lookup_url_kwarg = LOOKUP
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "list": _READ,
        "retrieve": _READ,
        "create": INTEGRATIONS_ACTIONS[IntegrationsAction.BRANCH_LINK_CREATE],
        "deactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.BRANCH_LINK_DEACTIVATE],
        "reactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.BRANCH_LINK_REACTIVATE],
    }

    @extend_schema(
        operation_id="branch_links_list",
        summary="Los vínculos de sucursales con integraciones de la organización activa",
        tags=[INTEGRATIONS_TAG],
        parameters=[BranchLinkListQuerySerializer],
        responses={
            200: BranchLinkSerializer(many=True),
            (400, PROBLEM_CONTENT_TYPE): _LIST_BAD_REQUEST,
            (404, PROBLEM_CONTENT_TYPE): _FILTER_NOT_FOUND,
        },
    )
    def list(self, request: Request) -> Response:
        query = BranchLinkListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        ctx = self.tenant
        page = self.paginate_queryset(list_links(ctx, **query.filters()))
        views = [branch_link_view(link, ctx) for link in page or []]
        return self.get_paginated_response(self.get_serializer(views, many=True).data)

    @extend_schema(
        operation_id="branch_links_create",
        summary="Crea el vínculo de una sucursal con una integración",
        description=(
            "Con store_mode create o import llama al proveedor antes de guardar; si el proveedor "
            "lo rechaza o no responde, no se guarda nada. Repetir un create que falló no duplica "
            "el Store."
        ),
        tags=[INTEGRATIONS_TAG],
        request=BranchLinkCreateSerializer,
        responses={
            201: BranchLinkSerializer,
            (400, PROBLEM_CONTENT_TYPE): _CREATE_BAD_REQUEST,
            (403, PROBLEM_CONTENT_TYPE): _CREATE_FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): _CREATE_NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): _CREATE_CONFLICT,
            (503, PROBLEM_CONTENT_TYPE): PROVIDER_UNAVAILABLE,
        },
    )
    def create(self, request: Request) -> Response:
        payload = strict_body(request, _CREATE_FIELDS, name_unknown=True)
        ids = BranchLinkIdsSerializer(data=payload)
        ids.is_valid(raise_exception=True)
        ctx = self.tenant
        link = create_branch_link(
            ctx,
            branch_id=ids.validated_data["branch_id"],
            integration_id=ids.validated_data["integration_id"],
            store_mode=payload.get("store_mode"),
            store_ref=payload.get("store_ref"),
            data=payload.get("data"),
        )
        data = self.get_serializer(branch_link_view(link, ctx)).data
        return Response(data, status=status.HTTP_201_CREATED)

    @extend_schema(
        operation_id="branch_links_retrieve",
        summary="Un vínculo de una sucursal con una integración, activo o no",
        tags=[INTEGRATIONS_TAG],
        parameters=[BRANCH_LINK_ID],
        responses={
            200: BranchLinkSerializer,
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        },
    )
    def retrieve(self, request: Request, **kwargs: Any) -> Response:
        ctx = self.tenant
        link = get_link(ctx, _link_id(self))
        return Response(self.get_serializer(branch_link_view(link, ctx)).data)

    @extend_schema(
        operation_id="branch_links_deactivate",
        summary="Desactiva un vínculo de una sucursal con una integración",
        description=(
            "Sus Cajas no cambian de estado, pero dejan de admitir cobros nuevos. No llama al "
            "proveedor."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[BRANCH_LINK_ID],
        request=None,
        responses=_WRITE_RESPONSES,
    )
    def deactivate(self, request: Request, **kwargs: Any) -> Response:
        ctx = self.tenant
        link = deactivate_link(ctx, _link_id(self))
        return Response(self.get_serializer(branch_link_view(link, ctx)).data)

    @extend_schema(
        operation_id="branch_links_reactivate",
        summary="Reactiva un vínculo de una sucursal con una integración",
        description=(
            "Es el mismo vínculo, con su referencia al Store, sin llamar al proveedor. No exige "
            "que la integración ni la sucursal estén activas; mientras no lo estén, sus Cajas no "
            "admiten cobros nuevos."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[BRANCH_LINK_ID],
        request=None,
        responses=_WRITE_RESPONSES,
    )
    def reactivate(self, request: Request, **kwargs: Any) -> Response:
        ctx = self.tenant
        link = reactivate_link(ctx, _link_id(self))
        return Response(self.get_serializer(branch_link_view(link, ctx)).data)


class BranchLinkPosViewSet(TenantViewSet):
    """Apart from ``BranchLinkViewSet``: its pagination would publish this plain list as a page."""

    serializer_class = ProviderResourceSerializer
    pagination_class = None
    lookup_url_kwarg = LOOKUP
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "provider_pos": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_PROVIDER_LOOKUP],
    }

    def integration_id(self) -> uuid.UUID:
        """What ``ProviderLookupThrottle`` counts in; another organization's link is ``404``."""
        return get_link(self.tenant, _link_id(self)).integration_id

    def get_throttles(self) -> list[BaseThrottle]:
        return [*super().get_throttles(), ProviderLookupThrottle()]

    @extend_schema(
        operation_id="branch_links_provider_pos_list",
        summary="Los POS del Store de un vínculo en el proveedor, para importar uno a una caja",
        description=(
            "Solo owner y admin. Los lee del proveedor en el momento; no se guardan. La `ref` es "
            "la que se manda en `provider_ref` al crear una caja con `mode=import`. Un vínculo "
            "sin Store no tiene ninguno."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[BRANCH_LINK_ID],
        responses={
            200: ProviderResourceSerializer(many=True),
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (403, PROBLEM_CONTENT_TYPE): _LOOKUP_FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): LOOKUP_CONFLICT,
            (429, PROBLEM_CONTENT_TYPE): LOOKUP_THROTTLED,
            (503, PROBLEM_CONTENT_TYPE): PROVIDER_UNAVAILABLE,
        },
    )
    def provider_pos(self, request: Request, **kwargs: Any) -> Response:
        listed = list_provider_pos(self.tenant, _link_id(self))
        rows = [{"ref": pos.ref.value, "name": pos.name} for pos in listed]
        return Response(self.get_serializer(rows, many=True).data)
