"""The ``POST /api/integrations/{id}/{action}/`` routes of an integration (design.md §6.1).

``test-connection/`` (RF-INT-05, RN-INT-10): ``integration.test_connection``, owner and admin,
``WRITE`` (``403`` for operator and viewer, AC-INT-11; ``409 organization_suspended``, Q-417 a)).
No body; it runs ``services/test_connection.py`` and answers ``200 {connection_status,
connection_reason, connection_checked_at, account_id}`` from the integration as written: the
normalized ``reason`` only, never a credential nor the provider's body (AC-INT-13). The service's
``409`` (``invalid_transition``, ``conflict``, ``account_mismatch``, ``account_already_connected``)
reach the exception handler as they are. ``ConnectionTestThrottle`` (``api/throttling.py``) limits
it per organization and integration (``429 throttled`` with ``Retry-After``, RNF-INT-08); the other
actions of this view keep the platform's throttles only.

``webhook-key/regenerate/`` (RN-INT-27, RF-INT-14): ``integration.regenerate_webhook_key``, owner
and admin, ``WRITE`` (``403`` for operator and viewer, AC-INT-11; ``409 organization_suspended``,
AC-INT-17). No body; it answers ``200 {webhook_route_key}`` with the new key, the only place it
goes (``services/webhook_key.py``). The previous one stops routing when the transaction commits.

``PUT …/credentials/`` (RF-INT-04, design.md §4.3): ``integration.replace_credentials``, owner and
admin, ``WRITE`` (``403``, AC-INT-11; ``409 organization_suspended`` before any call to the
provider, AC-INT-17). The body is strict: only ``credentials`` (any other key, ``organization_id``
or ``name`` among them, is ``unknown_field`` and nothing runs). The rest is
``services/replace_credentials.py``; its refusals (``400 validation_error`` /
``connection_test_failed``, ``409 invalid_transition`` / ``conflict`` / ``account_mismatch`` /
``account_already_connected``) reach the exception handler as they are. ``200``: the integration as
its manager reads it plus ``connection_test{result, reason}``, the status and reason the test left
saved, as the create answers. No credential value comes back nor reaches an error (RN-INT-04). The
throttle is the platform's only: ``ConnectionTestThrottle`` is for the on-demand test (§6.3).

``deactivate/``, ``reactivate/`` and ``disconnect/`` (RF-INT-06, RN-INT-14, RN-INT-18, RN-INT-24):
``integration.deactivate``/``reactivate``/``disconnect``, owner and admin, ``WRITE`` (``403`` for
operator and viewer, AC-INT-11; ``409 organization_suspended``, AC-INT-17). No body yet: they run
``services/integration_lifecycle.py`` and answer ``200 Integration`` as the actor reads it
(``api/representation.py``). A transition the state does not admit is ``409 invalid_transition``
with ``transition.rejected`` (AC-INT-25); disconnecting with ``pending`` charges is ``409
pending_charges`` (AC-INT-33); reactivating a disconnected one is ``400`` ``credentials``:
``required`` until T-INT-34 adds the ``{credentials}`` body. There is no ``DELETE``: the detail
route maps none, so it is ``405`` and nothing is ever deleted by the API (AC-INT-33).

Each action is mounted in ``urls.py`` with ``as_view({"post": ...})``, not with ``@action``
(``tasks.md``, "Ajustes al diseño"): drf-spectacular keeps the ``@extend_schema`` of an ``@action``
in its ``as_view()`` initkwargs, and the cross-tenant suite refuses any initkwarg that could replace
the guard. ``ActionPermission`` reads the action by name all the same.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import BaseThrottle

from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    FORBIDDEN,
    INTEGRATION_ID,
    INTEGRATIONS_TAG,
    NOT_FOUND,
    ORGANIZATION_REQUIRED,
    SUSPENDED,
    IntegrationBaseViewSet,
    problem,
)
from apps.integrations.api.representation import integration_views
from apps.integrations.api.serializers.integrations import (
    IntegrationCreatedSerializer,
    IntegrationSerializer,
)
from apps.integrations.api.throttling import ConnectionTestThrottle
from apps.integrations.domain.connection import IntegrationConnectionStatus
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.models import Integration
from apps.integrations.selectors.integrations import get_integration
from apps.integrations.services import integration_lifecycle as lifecycle
from apps.integrations.services.replace_credentials import replace_credentials
from apps.integrations.services.test_connection import run_manual_connection_test
from apps.integrations.services.webhook_key import regenerate_webhook_key
from apps.tenancy.api.base import ORGANIZATION_BUSY_RESPONSE
from apps.tenancy.services.fields import unknown_field_errors


class WebhookRouteKeySerializer(serializers.Serializer[dict[str, str]]):
    webhook_route_key = serializers.CharField(
        read_only=True,
        help_text=(
            "Identificador de ruteo de webhooks de la integración, parte de la URL que se pega en "
            "el panel del proveedor. No es una credencial: no autentica (RN-INT-27)."
        ),
    )


class ConnectionTestResultSerializer(serializers.Serializer[dict[str, Any]]):
    connection_status = serializers.ChoiceField(
        choices=[status.value for status in IntegrationConnectionStatus], read_only=True
    )
    connection_reason = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Motivo normalizado si no se pudo verificar la conexión; null si conectó.",
    )
    connection_checked_at = serializers.DateTimeField(read_only=True, allow_null=True)
    account_id = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Identificador de la cuenta del proveedor; null mientras no se conoce.",
    )

    class Meta:
        ref_name = "ConnectionTestResult"


TEST_CONFLICT = problem(
    "code: invalid_transition (desconectada) · conflict (las credenciales cambiaron durante la "
    "prueba) · account_mismatch (otra cuenta) · account_already_connected · "
    "organization_suspended"
)
THROTTLED = problem("code: throttled (demasiadas pruebas de esta integración; con Retry-After)")
TEST_CONNECTION = "test_connection"
_REPLACE_FIELDS = frozenset({"credentials"})
_REPLACE_BAD_REQUEST = problem(
    "code: validation_error (unknown_field si el cuerpo trae otra clave que credentials; un campo "
    "de credentials inválido, nombrado como credentials.<campo>, nunca su valor; too_large) · "
    "connection_test_failed (con reason: auth_invalid, provider_validation, provider_rejected o "
    "provider_not_found; quedan las credenciales anteriores) · organization_required"
)
_REPLACE_CONFLICT = problem(
    "code: invalid_transition (desconectada: se reactiva con credenciales nuevas) · conflict (la "
    "integración cambió durante la prueba; cargá las credenciales de nuevo) · account_mismatch "
    "(las credenciales son de otra cuenta) · account_already_connected (el cuerpo es siempre el "
    "mismo) · organization_suspended"
)


# The body of PUT /api/integrations/{id}/credentials/, for the contract: the service validates it.
class IntegrationCredentialsReplaceSerializer(serializers.Serializer[dict[str, Any]]):
    credentials = serializers.DictField(
        write_only=True,
        help_text=(
            "El juego completo de credenciales que pide el proveedor. Nunca vuelve en una "
            "respuesta: de un secreto solo se informa que está configurado."
        ),
    )

    class Meta:
        ref_name = "IntegrationCredentialsReplace"


def _replace_body(request: Request) -> Mapping[str, object]:
    """The body as an object with ``credentials`` only; never echoes a value."""
    body: Any = request.data
    if not isinstance(body, Mapping):
        raise ValidationError({"non_field_errors": ["El cuerpo tiene que ser un objeto."]})
    unknown = unknown_field_errors(body.keys(), _REPLACE_FIELDS)
    if unknown:
        raise ValidationError(unknown)
    return body


_TRANSITION = "invalid_transition (el estado actual no admite la acción)"
_TRANSITION_CONFLICT = problem(f"code: {_TRANSITION} · organization_suspended")
_DISCONNECT_CONFLICT = problem(
    f"code: pending_charges (tiene cobros pendientes; nada cambió) · {_TRANSITION} · "
    "organization_suspended"
)
_REACTIVATE_BAD_REQUEST = problem(
    "code: validation_error (credentials: required si está desconectada; name: taken si otra "
    "integración activa usa el nombre) · organization_required"
)


def _lifecycle_responses(bad_request: OpenApiResponse, conflict: OpenApiResponse) -> dict[Any, Any]:
    return {
        200: IntegrationSerializer,
        (400, PROBLEM_CONTENT_TYPE): bad_request,
        (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
        (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        (409, PROBLEM_CONTENT_TYPE): conflict,
        (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
    }


class IntegrationActionsViewSet(IntegrationBaseViewSet):
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        TEST_CONNECTION: INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_TEST_CONNECTION],
        "regenerate_webhook_key": INTEGRATIONS_ACTIONS[
            IntegrationsAction.INTEGRATION_REGENERATE_WEBHOOK_KEY
        ],
        "replace_credentials": INTEGRATIONS_ACTIONS[
            IntegrationsAction.INTEGRATION_REPLACE_CREDENTIALS
        ],
        # RF-INT-06 (T-INT-33).
        "deactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_DEACTIVATE],
        "reactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_REACTIVATE],
        "disconnect": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_DISCONNECT],
    }

    def get_throttles(self) -> list[BaseThrottle]:
        throttles = list(super().get_throttles())
        if self.action == TEST_CONNECTION:
            throttles.append(ConnectionTestThrottle())
        return throttles

    @extend_schema(
        operation_id="integrations_test_connection",
        summary="Prueba la conexión de una integración con sus credenciales guardadas",
        description=(
            "Llama al proveedor con las credenciales guardadas y actualiza el estado de conexión. "
            "La respuesta lleva solo el motivo normalizado, nunca el cuerpo del proveedor."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=None,
        responses={
            200: ConnectionTestResultSerializer,
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): TEST_CONFLICT,
            (429, PROBLEM_CONTENT_TYPE): THROTTLED,
            (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
        },
    )
    def test_connection(self, request: Request, **kwargs: Any) -> Response:
        integration = run_manual_connection_test(self.tenant, self.integration_id())
        result = {
            "connection_status": integration.connection_status,
            "connection_reason": integration.connection_reason,
            "connection_checked_at": integration.connection_checked_at,
            "account_id": integration.account_id,
        }
        return Response(ConnectionTestResultSerializer(result).data)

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

    @extend_schema(
        operation_id="integrations_credentials_replace",
        summary="Reemplaza las credenciales de una integración con un juego probado",
        description=(
            "Solo owner y admin. Antes de guardar se prueba la conexión con el juego nuevo: si el "
            "proveedor lo rechaza o es de otra cuenta, quedan las credenciales anteriores; si no "
            "responde, se guarda con connection_error. La respuesta trae la integración y el "
            "resultado de esa prueba; las credenciales no vuelven nunca."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=IntegrationCredentialsReplaceSerializer,
        responses={
            200: IntegrationCreatedSerializer,
            (400, PROBLEM_CONTENT_TYPE): _REPLACE_BAD_REQUEST,
            (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
            (409, PROBLEM_CONTENT_TYPE): _REPLACE_CONFLICT,
            (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
        },
    )
    def replace_credentials(self, request: Request, **kwargs: Any) -> Response:
        payload = _replace_body(request)
        ctx = self.tenant
        replaced = replace_credentials(
            ctx, self.integration_id(), credentials=payload.get("credentials")
        )
        [view] = integration_views(ctx, [get_integration(ctx, replaced.integration.pk)])
        view["connection_test"] = {
            "result": replaced.integration.connection_status,
            "reason": replaced.integration.connection_reason,
        }
        return Response(IntegrationCreatedSerializer(view).data)

    # --- RF-INT-06: the lifecycle (T-INT-33) ---

    def _integration(self, integration: Integration) -> Response:
        """The integration as it stays, read again as the actor may read it (design.md §6.5)."""
        ctx = self.tenant
        [view] = integration_views(ctx, [get_integration(ctx, integration.pk)])
        return Response(IntegrationSerializer(view).data)

    @extend_schema(
        operation_id="integrations_deactivate",
        summary="Desactiva una integración (no se borra nunca)",
        description=(
            "Deja de admitir cobros nuevos. Conserva las credenciales, la cuenta, los vínculos y "
            "las cajas. No llama al proveedor."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=None,
        responses=_lifecycle_responses(ORGANIZATION_REQUIRED, _TRANSITION_CONFLICT),
    )
    def deactivate(self, request: Request, **kwargs: Any) -> Response:
        integration = lifecycle.deactivate_integration(self.tenant, self.integration_id())
        return self._integration(integration)

    @extend_schema(
        operation_id="integrations_reactivate",
        summary="Reactiva una integración inactiva",
        description=(
            "Vuelve a activa con sus credenciales, sin llamar al proveedor. Una desconectada "
            "necesita credenciales nuevas."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=None,
        responses=_lifecycle_responses(_REACTIVATE_BAD_REQUEST, _TRANSITION_CONFLICT),
    )
    def reactivate(self, request: Request, **kwargs: Any) -> Response:
        integration = lifecycle.reactivate_integration(self.tenant, self.integration_id())
        return self._integration(integration)

    @extend_schema(
        operation_id="integrations_disconnect",
        summary="Desconecta una integración: borra sus credenciales",
        description=(
            "Queda inactiva y sin credenciales; conserva la cuenta, los vínculos, las cajas y el "
            "histórico. Se rechaza si tiene cobros pendientes. No llama al proveedor."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=None,
        responses=_lifecycle_responses(ORGANIZATION_REQUIRED, _DISCONNECT_CONFLICT),
    )
    def disconnect(self, request: Request, **kwargs: Any) -> Response:
        integration = lifecycle.disconnect_integration(self.tenant, self.integration_id())
        return self._integration(integration)
