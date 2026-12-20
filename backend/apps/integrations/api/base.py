"""The base of every ``/api/integrations/{id}/…`` view (design.md §3.3, §6).

``IntegrationBaseViewSet`` is a ``TenantViewSet`` of SPEC-02: ``X-Organization-Id`` names the
organization, the resolution checks the membership and the role on every request, and each action
needs its ``ActionSpec`` of ``domain/permissions.py`` (``403`` role, ``409`` suspended, RN-INT-08,
RN-INT-15). The routes name the integration with Django's ``uuid`` converter (design.md §7): an id
that is not a UUID never reaches the view; one of another organization and one that does not exist
are the same ``404 not_found`` (RN-INT-09).

Every answer of these views is ``Cache-Control: no-store`` (Q-449 a)), errors included: the
representation of an integration carries its webhook route key for owner and admin. It is set here,
not in each action, so that a new action of the module cannot forget it. A view that answers the
key has to extend this class.

The schema pieces every operation of the module shares live here too: the tag, the path parameter
and the problems of §6.1.
"""

from __future__ import annotations

import uuid

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.schema import PROBLEM
from apps.integrations.errors import integration_not_found
from apps.tenancy.api.base import TenantViewSet

INTEGRATIONS_TAG = "integrations"
LOOKUP = "id"

INTEGRATION_ID = OpenApiParameter(
    name=LOOKUP,
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
    description="La integración.",
)


def problem(description: str) -> OpenApiResponse:
    return OpenApiResponse(
        response={"$ref": f"#/components/schemas/{PROBLEM}"}, description=description
    )


# design.md §6.1: every operation also documents organization_required and organization_not_found.
ORGANIZATION_REQUIRED = problem("code: organization_required (falta X-Organization-Id)")
FORBIDDEN = problem("code: forbidden (solo owner y admin gestionan integraciones)")
NOT_FOUND = problem(
    "code: not_found (no existe o es de otra organización: el mismo cuerpo) · "
    "organization_not_found"
)
SUSPENDED = problem("code: organization_suspended (la organización está suspendida)")


class IntegrationBaseViewSet(TenantViewSet):
    lookup_url_kwarg = LOOKUP

    def finalize_response(
        self, request: Request, response: Response, *args: object, **kwargs: object
    ) -> Response:
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response

    def integration_id(self) -> uuid.UUID:
        """The id of the URL; the ``uuid`` converter already parsed it."""
        value = self.kwargs.get(LOOKUP)
        if not isinstance(value, uuid.UUID):  # a route mounted without the converter
            raise integration_not_found()
        return value
