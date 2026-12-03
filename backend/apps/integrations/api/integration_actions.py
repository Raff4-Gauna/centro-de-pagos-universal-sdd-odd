"""The ``POST /api/integrations/{id}/{action}/`` routes of an integration (design.md §6.1).

``webhook-key/regenerate/`` (RN-INT-27, RF-INT-14): ``integration.regenerate_webhook_key``, owner
and admin, ``WRITE`` (``403`` for operator and viewer, AC-INT-11; ``409 organization_suspended``,
AC-INT-17). No body; it answers ``200 {webhook_route_key}`` with the new key, the only place it
goes (``services/webhook_key.py``). The previous one stops routing when the transaction commits.

Each action is mounted in ``urls.py`` with ``as_view({"post": ...})``, not with ``@action``
(``tasks.md``, "Ajustes al diseño"): drf-spectacular keeps the ``@extend_schema`` of an ``@action``
in its ``as_view()`` initkwargs, and the cross-tenant suite refuses any initkwarg that could replace
the guard. ``ActionPermission`` reads the action by name all the same.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    FORBIDDEN,
    INTEGRATION_ID,
    INTEGRATIONS_TAG,
    NOT_FOUND,
    ORGANIZATION_REQUIRED,
    SUSPENDED,
    IntegrationBaseViewSet,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.services.webhook_key import regenerate_webhook_key
from apps.tenancy.api.base import ORGANIZATION_BUSY_RESPONSE


class WebhookRouteKeySerializer(serializers.Serializer[dict[str, str]]):
    webhook_route_key = serializers.CharField(
        read_only=True,
        help_text=(
            "Identificador de ruteo de webhooks de la integración, parte de la URL que se pega en "
            "el panel del proveedor. No es una credencial: no autentica (RN-INT-27)."
        ),
    )


class IntegrationActionsViewSet(IntegrationBaseViewSet):
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "regenerate_webhook_key": INTEGRATIONS_ACTIONS[
            IntegrationsAction.INTEGRATION_REGENERATE_WEBHOOK_KEY
        ],
    }

    @extend_schema(
        operation_id="integrations_webhook_key_regenerate",
        summary="Regenera el identificador de webhooks de una integración",
        description=(
            "El anterior deja de identificar a la integración en el mismo momento: hay que pegar "
            "la URL nueva en el panel del proveedor."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=None,
        responses={
            200: WebhookRouteKeySerializer,
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): SUSPENDED,
            (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
        },
    )
    def regenerate_webhook_key(self, request: Request, **kwargs: Any) -> Response:
        key = regenerate_webhook_key(self.tenant, self.integration_id())
        return Response(WebhookRouteKeySerializer({"webhook_route_key": key}).data)
