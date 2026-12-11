"""``/api/integrations/``: the integrations of the organization (RF-INT-03, design.md §6.1).

An ``IntegrationBaseViewSet`` (``TenantViewSet`` of SPEC-02): ``X-Organization-Id`` names the
organization and the resolution checks the membership and reads the role on every request (a
superuser or staff without membership is ``404 organization_not_found``, AC-INT-12). ``list`` and
``retrieve`` are ``integration.read``: every role, also with the organization suspended
(``READ``, AC-INT-17).

- ``GET /api/integrations/`` lists the integrations in every activity status, or only those of
  ``?status=active|inactive|disconnected``; paginated as the other lists
  (``HubPageNumberPagination``). Another organization's never appear (AC-INT-10).
- ``GET /api/integrations/{id}/``: one integration in any status. One of another organization and
  one that does not exist are the same ``404 not_found`` (RN-INT-09, AC-INT-10); the route uses the
  ``uuid`` converter (design.md §7), so an id that is not a UUID never reaches the view.

Each one is the representation of design.md §6.5 (``api/representation.py``): the summary for
every role, plus ``management`` for owner and admin. Creating, editing and the lifecycle arrive with
their own tasks; until then ``POST``, ``PATCH``, ``PUT`` and ``DELETE`` here are ``405``.

- ``GET /api/integrations/{id}/capabilities/`` (RF-INT-07, RN-INT-11): ``200 {capabilities[]}``,
  exactly what the integration's adapter declares (``selectors/catalog.py::capabilities_of``, never
  the database; AC-INT-15). ``integration.capabilities``: every role (AC-INT-30), also suspended
  (``READ``). Another organization's is the same ``404 not_found`` (AC-INT-10). As in the
  representation (Q-422 a)), a provider with its flag off keeps its capabilities and one out of the
  registry answers ``[]``.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.pagination import HubPageNumberPagination
from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    INTEGRATION_ID,
    INTEGRATIONS_TAG,
    NOT_FOUND,
    ORGANIZATION_REQUIRED,
    IntegrationBaseViewSet,
    problem,
)
from apps.integrations.api.representation import integration_views
from apps.integrations.api.serializers.integrations import (
    IntegrationListQuerySerializer,
    IntegrationSerializer,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.engine import Capability
from apps.integrations.selectors.catalog import capabilities_of
from apps.integrations.selectors.integrations import get_integration, list_integrations

_READ = INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_READ]
_CAPABILITIES = INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_CAPABILITIES]
_LIST_BAD_REQUEST = problem(
    "code: validation_error (status que no es active, inactive ni disconnected) · "
    "organization_required"
)
_ORGANIZATION_NOT_FOUND = problem(
    "code: organization_not_found (sin membership en la organización)"
)
_ROLES = (
    "Todos los roles. owner y admin reciben además management (credenciales como «configurado» "
    "y fecha, nunca el valor de un secreto); operator y viewer, solo el resumen."
)


class IntegrationCapabilitiesSerializer(serializers.Serializer[dict[str, Any]]):
    capabilities = serializers.ListField(
        child=serializers.ChoiceField(choices=[capability.value for capability in Capability]),
        read_only=True,
        help_text=(
            "Las que declara el adaptador de la integración, ordenadas. Vacía si el proveedor ya "
            "no está registrado."
        ),
    )

    class Meta:
        ref_name = "IntegrationCapabilities"


class IntegrationViewSet(IntegrationBaseViewSet):
    serializer_class = IntegrationSerializer
    pagination_class = HubPageNumberPagination
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "list": _READ,
        "retrieve": _READ,
        "capabilities": _CAPABILITIES,
    }

    @extend_schema(
        operation_id="integrations_list",
        summary="Las integraciones de la organización activa",
        description=_ROLES,
        tags=[INTEGRATIONS_TAG],
        parameters=[IntegrationListQuerySerializer],
        responses={
            200: IntegrationSerializer(many=True),
            (400, PROBLEM_CONTENT_TYPE): _LIST_BAD_REQUEST,
            (404, PROBLEM_CONTENT_TYPE): _ORGANIZATION_NOT_FOUND,
        },
    )
    def list(self, request: Request) -> Response:
        query = IntegrationListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        ctx = self.tenant
        page = self.paginate_queryset(list_integrations(ctx, status=query.status_filter()))
        views = integration_views(ctx, page or [])
        return self.get_paginated_response(self.get_serializer(views, many=True).data)

    @extend_schema(
        operation_id="integrations_retrieve",
        summary="Una integración, en cualquier estado",
        description=_ROLES,
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        responses={
            200: IntegrationSerializer,
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        },
    )
    def retrieve(self, request: Request, **kwargs: Any) -> Response:
        ctx = self.tenant
        [view] = integration_views(ctx, [get_integration(ctx, self.integration_id())])
        return Response(self.get_serializer(view).data)

    @extend_schema(
        operation_id="integrations_capabilities",
        summary="Las capacidades que declara el adaptador de una integración",
        description=(
            "Todos los roles. Las declara el adaptador; la interfaz no las fija de antemano."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        responses={
            200: IntegrationCapabilitiesSerializer,
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        },
    )
    def capabilities(self, request: Request, **kwargs: Any) -> Response:
        integration = get_integration(self.tenant, self.integration_id())
        declared = sorted(capability.value for capability in capabilities_of(integration))
        return Response(IntegrationCapabilitiesSerializer({"capabilities": declared}).data)
