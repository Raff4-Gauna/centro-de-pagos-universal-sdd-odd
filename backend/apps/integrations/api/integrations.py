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
every role, plus ``management`` for owner and admin. Replacing credentials
is ``PUT …/credentials/`` (``api/integration_actions.py``) and the lifecycle ``POST …/deactivate/``,
``…/reactivate/`` and ``…/disconnect/`` (``api/integration_lifecycle.py``): ``PUT`` and ``DELETE``
here are ``405``.

- ``POST /api/integrations/`` (RF-INT-02, design.md §4.1): ``integration.create``, owner and admin
  (``403`` for operator and viewer, AC-INT-11), ``WRITE`` (``409 organization_suspended`` before
  any call to the provider, AC-INT-17). The body is strict: a key outside ``provider_code, name,
  environment, credentials, configuration`` (``organization_id`` among them) is ``unknown_field``
  and nothing runs (AC-INT-02); the organization is always the header's. The rest is
  ``services/create_integration.py``. ``201``: the integration as its creator reads it plus
  ``connection_test{result, reason}``, the status and reason the test left saved. The credentials
  never come back, nor reach an error (RN-INT-04).

- ``PATCH /api/integrations/{id}/`` (RF-INT-04, design.md §6.1): ``integration.update``, owner and
  admin (``403`` for operator and viewer, AC-INT-11), ``WRITE`` (``409 organization_suspended``,
  AC-INT-17). ``{name?, configuration?}``: ``environment`` is ``read_only`` (Q-414 a)), any other
  key (``credentials`` among them) is ``unknown_field``; a name taken by another active
  integration is ``409 conflict``. Editing never tests the connection (AC-INT-31). The rest is
  ``services/update_integration.py``; ``200``: the integration as the editor reads it.

- ``GET /api/integrations/{id}/capabilities/`` (RF-INT-07, RN-INT-11): ``200 {capabilities[]}``,
  exactly what the integration's adapter declares (``selectors/catalog.py::capabilities_of``, never
  the database; AC-INT-15). ``integration.capabilities``: every role (AC-INT-30), also suspended
  (``READ``). Another organization's is the same ``404 not_found`` (AC-INT-10). As in the
  representation (Q-422 a)), a provider with its flag off keeps its capabilities and one out of the
  registry answers ``[]``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.pagination import HubPageNumberPagination
from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    FORBIDDEN,
    INTEGRATION_ID,
    INTEGRATIONS_TAG,
    NOT_FOUND,
    ORGANIZATION_REQUIRED,
    IntegrationBaseViewSet,
    problem,
)
from apps.integrations.api.integration_actions import refuse_unstorable_keys
from apps.integrations.api.representation import integration_views
from apps.integrations.api.serializers.integrations import (
    IntegrationCreatedSerializer,
    IntegrationCreateSerializer,
    IntegrationListQuerySerializer,
    IntegrationSerializer,
    IntegrationUpdateSerializer,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.engine import Capability
from apps.integrations.selectors.catalog import capabilities_of
from apps.integrations.selectors.integrations import get_integration, list_integrations
from apps.integrations.services.create_integration import create_integration
from apps.integrations.services.update_integration import update_integration
from apps.tenancy.api.base import ORGANIZATION_BUSY_RESPONSE
from apps.tenancy.services.fields import unknown_field_errors

_READ = INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_READ]
_CAPABILITIES = INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_CAPABILITIES]
_LIST_BAD_REQUEST = problem(
    "code: validation_error (status que no es active, inactive ni disconnected) · "
    "organization_required"
)
_ORGANIZATION_NOT_FOUND = problem(
    "code: organization_not_found (sin membership en la organización)"
)
_CREATE_FIELDS = frozenset({"provider_code", "name", "environment", "credentials", "configuration"})
_CREATE_BAD_REQUEST = problem(
    "code: validation_error (unknown_field si el cuerpo trae otra clave, como organization_id; "
    "provider_code: not_available; environment fuera de los del proveedor; un campo de "
    "credentials o configuration inválido, nombrado como credentials.<campo>, nunca su valor; "
    "too_large) · connection_test_failed (con reason: auth_invalid, provider_validation, "
    "provider_rejected o provider_not_found; no se guardó nada) · organization_required"
)
_CREATE_CONFLICT = problem(
    "code: conflict (ya hay una integración activa con ese nombre) · account_already_connected "
    "(la cuenta del proveedor ya está conectada; el cuerpo es siempre el mismo) · "
    "organization_suspended"
)
_UPDATE_BAD_REQUEST = problem(
    "code: validation_error (environment: read_only; unknown_field si el cuerpo trae otra clave, "
    "como credentials u organization_id; name vacío o de más de 120 caracteres; un campo de "
    "configuration inválido, nombrado como configuration.<campo>, nunca su valor) · "
    "organization_required"
)
_UPDATE_CONFLICT = problem(
    "code: conflict (ya hay otra integración activa con ese nombre) · organization_suspended"
)
_ROLES = (
    "Todos los roles. owner y admin reciben además management (credenciales como «configurado» "
    "y fecha, nunca el valor de un secreto); operator y viewer, solo el resumen."
)


def _object_body(request: Request) -> Mapping[str, object]:
    body: Any = request.data
    if not isinstance(body, Mapping):
        raise ValidationError({"non_field_errors": ["El cuerpo tiene que ser un objeto."]})
    refuse_unstorable_keys(body)
    return body


def _create_body(request: Request) -> Mapping[str, object]:
    """The body as an object with only the keys of a create (AC-INT-02); never echoes a value."""
    body = _object_body(request)
    unknown = unknown_field_errors(body.keys(), _CREATE_FIELDS)
    if unknown:
        raise ValidationError(unknown)
    return body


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
        "create": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_CREATE],
        "partial_update": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_UPDATE],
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
        operation_id="integrations_create",
        summary="Crea una integración con credenciales probadas",
        description=(
            "Solo owner y admin. Antes de guardar se prueba la conexión con el proveedor: si la "
            "rechaza no se guarda nada; si no responde, se guarda con connection_error. La "
            "respuesta trae la integración y el resultado de esa prueba; las credenciales no "
            "vuelven nunca."
        ),
        tags=[INTEGRATIONS_TAG],
        request=IntegrationCreateSerializer,
        responses={
            201: IntegrationCreatedSerializer,
            (400, PROBLEM_CONTENT_TYPE): _CREATE_BAD_REQUEST,
            (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): _ORGANIZATION_NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): _CREATE_CONFLICT,
            (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
        },
    )
    def create(self, request: Request) -> Response:
        payload = _create_body(request)
        ctx = self.tenant
        created = create_integration(
            ctx,
            provider_code=payload.get("provider_code"),
            name=payload.get("name"),
            environment=payload.get("environment"),
            credentials=payload.get("credentials"),
            configuration=payload.get("configuration"),
        )
        [view] = integration_views(ctx, [get_integration(ctx, created.integration.pk)])
        integration = created.integration
        view["connection_test"] = {
            "result": integration.connection_status,
            "reason": integration.connection_reason,
        }
        data = IntegrationCreatedSerializer(view).data
        return Response(data, status=status.HTTP_201_CREATED)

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
        operation_id="integrations_partial_update",
        summary="Edita el nombre y la configuración de una integración",
        description=(
            "Solo owner y admin. El ambiente no se cambia y las credenciales se reemplazan en su "
            "propia ruta. Editar no prueba la conexión con el proveedor."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=IntegrationUpdateSerializer,
        responses={
            200: IntegrationSerializer,
            (400, PROBLEM_CONTENT_TYPE): _UPDATE_BAD_REQUEST,
            (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): _UPDATE_CONFLICT,
            (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
        },
    )
    def partial_update(self, request: Request, **kwargs: Any) -> Response:
        ctx = self.tenant
        updated = update_integration(ctx, self.integration_id(), _object_body(request))
        [view] = integration_views(ctx, [get_integration(ctx, updated.pk)])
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
