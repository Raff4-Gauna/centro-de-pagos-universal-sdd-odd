"""``GET /api/integration-providers/``: the providers the organization may connect (RF-INT-01).

A ``TenantViewSet`` of SPEC-02: ``X-Organization-Id`` names the organization and the resolution
checks the membership and reads the role on every request. ``integration_provider.list`` is owner
and admin, ``READ`` (``403`` for operator and viewer, AC-INT-11; a suspended organization still
reads it, AC-INT-17).

The answer lists the enabled providers (registered in the engine and with their flag on,
``selectors/catalog.py``; AC-INT-26), each with the fields its adapter declares, so the UI builds
the form without knowing the provider (AC-INT-27). It is the same for every organization and has
no values of any integration. It is a short list, not paginated (design.md §6.1).
"""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    FORBIDDEN,
    INTEGRATIONS_TAG,
    ORGANIZATION_REQUIRED,
    problem,
)
from apps.integrations.api.serializers.catalog import ProviderSerializer, provider_entry
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.selectors.catalog import list_enabled_providers
from apps.tenancy.api.base import TenantViewSet

_ORGANIZATION_NOT_FOUND = problem(
    "code: organization_not_found (sin membership en la organización)"
)


class ProviderCatalogViewSet(TenantViewSet):
    serializer_class = ProviderSerializer
    pagination_class = None
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "list": INTEGRATIONS_ACTIONS[IntegrationsAction.PROVIDER_LIST],
    }

    @extend_schema(
        operation_id="integration_providers_list",
        summary="Los proveedores que la organización puede conectar, con sus campos",
        description=(
            "Solo los registrados y habilitados. Cada campo es el que declara el adaptador, en su "
            "orden; nunca trae valores de ninguna integración."
        ),
        tags=[INTEGRATIONS_TAG],
        responses={
            200: ProviderSerializer(many=True),
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): _ORGANIZATION_NOT_FOUND,
        },
    )
    def list(self, request: Request) -> Response:
        entries = [provider_entry(adapter_cls) for adapter_cls in list_enabled_providers()]
        return Response(self.get_serializer(entries, many=True).data)
