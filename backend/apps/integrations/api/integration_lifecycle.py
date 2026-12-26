"""``POST /api/integrations/{id}/deactivate/``, ``…/reactivate/`` and ``…/disconnect/``.

RF-INT-06, RN-INT-14, RN-INT-18, RN-INT-24 (design.md §6.1): ``integration.deactivate``/
``reactivate``/``disconnect``, owner and admin, ``WRITE`` (``403`` for operator and viewer,
AC-INT-11; ``409 organization_suspended``, AC-INT-17). They run ``services/
integration_lifecycle.py`` and answer ``200 Integration`` as the actor reads it
(``api/representation.py``). A transition the state does not admit is ``409 invalid_transition``
with ``transition.rejected`` (AC-INT-25); disconnecting with ``pending`` charges is ``409
pending_charges`` (AC-INT-33). There is no ``DELETE``: the detail route maps none, so it is ``405``
and nothing is ever deleted by the API (AC-INT-33).

The bodies are strict: ``reactivate/`` takes ``{credentials?}`` and the other two take nothing; any
other key is ``400`` ``unknown_field`` and nothing runs.

- ``reactivate/`` without ``credentials`` brings back an inactive one, which keeps its set; the
  provider is not called. On a disconnected one it is ``400`` ``credentials``: ``required``.
- With ``credentials`` it brings back a disconnected one with that set, tested before saving
  (design.md §4.3, Q-427). On one that is not disconnected it is ``409 invalid_transition``, never
  a ``200`` that ignores the set (``PUT …/credentials/`` replaces it). The key decides, also with
  ``null``. The ``200`` adds ``connection_test{result, reason}``, built from the state the test
  left stored on the integration (``connection_status``/``connection_reason``), as ``PUT
  …/credentials/`` does, not from the provider's answer. The refusals of the service (``400
  validation_error``/``connection_test_failed``, ``409 account_mismatch``/
  ``account_already_connected``/``conflict``/``field_data_outdated``/``provider_not_registered``)
  reach the exception handler as they are. No credential value comes back nor reaches an error
  (RN-INT-04). The throttle is the platform's only (design.md §6.3).

Mounted with ``as_view({"post": ...})``, not with ``@action``: see ``api/integration_actions.py``.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    FORBIDDEN,
    INTEGRATION_ID,
    INTEGRATIONS_TAG,
    NOT_FOUND,
    IntegrationBaseViewSet,
    problem,
)
from apps.integrations.api.integration_actions import strict_body
from apps.integrations.api.representation import integration_views
from apps.integrations.api.serializers.integrations import (
    IntegrationReactivatedSerializer,
    IntegrationReactivateSerializer,
    IntegrationSerializer,
)
from apps.integrations.api.serializers.provider_lookup import (
    FIELD_DATA_OUTDATED,
    PROVIDER_NOT_REGISTERED,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.models import Integration
from apps.integrations.selectors.integrations import get_integration
from apps.integrations.services import integration_lifecycle as lifecycle
from apps.tenancy.api.base import ORGANIZATION_BUSY_RESPONSE

CREDENTIALS = "credentials"
_REACTIVATE_FIELDS = frozenset({CREDENTIALS})
_NO_FIELDS: frozenset[str] = frozenset()

_TRANSITION = "invalid_transition (el estado actual no admite la acción)"
_TRANSITION_CONFLICT = problem(f"code: {_TRANSITION} · organization_suspended")
_DISCONNECT_CONFLICT = problem(
    f"code: pending_charges (tiene cobros pendientes; nada cambió) · {_TRANSITION} · "
    "organization_suspended"
)
_NO_BODY_BAD_REQUEST = problem(
    "code: validation_error (unknown_field: no lleva cuerpo) · organization_required"
)
_REACTIVATE_BAD_REQUEST = problem(
    "code: validation_error (credentials: required si está desconectada; un campo de credentials "
    "inválido, nombrado como credentials.<campo>, nunca su valor; too_large; name: taken si otra "
    "integración activa usa el nombre; unknown_field si el cuerpo trae otra clave) · "
    "connection_test_failed (con reason: auth_invalid, provider_validation, provider_rejected o "
    "provider_not_found; sigue desconectada) · organization_required"
)
_REACTIVATE_CONFLICT = problem(
    "code: invalid_transition (ya está activa, o trae credentials y no está desconectada) · "
    "conflict (la integración cambió durante la prueba) · account_mismatch (las credenciales son "
    "de otra cuenta) · account_already_connected (el cuerpo es siempre el mismo) · "
    f"{FIELD_DATA_OUTDATED}, solo con credentials · {PROVIDER_NOT_REGISTERED}, solo con "
    "credentials · organization_suspended"
)


def _responses(
    bad_request: OpenApiResponse,
    conflict: OpenApiResponse,
    answer: type[serializers.Serializer[Any]] = IntegrationSerializer,
) -> dict[Any, Any]:
    return {
        200: answer,
        (400, PROBLEM_CONTENT_TYPE): bad_request,
        (403, PROBLEM_CONTENT_TYPE): FORBIDDEN,
        (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        (409, PROBLEM_CONTENT_TYPE): conflict,
        (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
    }


class IntegrationLifecycleViewSet(IntegrationBaseViewSet):
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "deactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_DEACTIVATE],
        "reactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_REACTIVATE],
        "disconnect": INTEGRATIONS_ACTIONS[IntegrationsAction.INTEGRATION_DISCONNECT],
    }

    def _view(self, integration: Integration) -> dict[str, Any]:
        """The integration as it stays, read again as the actor may read it (design.md §6.5)."""
        ctx = self.tenant
        [view] = integration_views(ctx, [get_integration(ctx, integration.pk)])
        return view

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
        responses=_responses(_NO_BODY_BAD_REQUEST, _TRANSITION_CONFLICT),
    )
    def deactivate(self, request: Request, **kwargs: Any) -> Response:
        strict_body(request, _NO_FIELDS, name_unknown=True)
        integration = lifecycle.deactivate_integration(self.tenant, self.integration_id())
        return Response(IntegrationSerializer(self._view(integration)).data)

    @extend_schema(
        operation_id="integrations_reactivate",
        summary="Reactiva una integración inactiva o desconectada",
        description=(
            "Una inactiva vuelve a activa con sus credenciales, sin cuerpo y sin llamar al "
            "proveedor. Una desconectada necesita credenciales nuevas de la misma cuenta, que se "
            "prueban antes de guardar: si el proveedor las rechaza o son de otra cuenta, sigue "
            "desconectada; si no responde, se guarda con connection_error. Solo entonces la "
            "respuesta trae connection_test; las credenciales no vuelven nunca."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[INTEGRATION_ID],
        request=IntegrationReactivateSerializer,
        responses=_responses(
            _REACTIVATE_BAD_REQUEST, _REACTIVATE_CONFLICT, IntegrationReactivatedSerializer
        ),
    )
    def reactivate(self, request: Request, **kwargs: Any) -> Response:
        body = strict_body(request, _REACTIVATE_FIELDS, name_unknown=False)
        ctx, integration_id = self.tenant, self.integration_id()
        if CREDENTIALS not in body:
            integration = lifecycle.reactivate_integration(ctx, integration_id)
            return Response(IntegrationReactivatedSerializer(self._view(integration)).data)
        integration = lifecycle.reactivate_with_credentials(
            ctx, integration_id, credentials=body[CREDENTIALS]
        )
        view = self._view(integration)
        view["connection_test"] = {
            "result": integration.connection_status,
            "reason": integration.connection_reason,
        }
        return Response(IntegrationReactivatedSerializer(view).data)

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
        responses=_responses(_NO_BODY_BAD_REQUEST, _DISCONNECT_CONFLICT),
    )
    def disconnect(self, request: Request, **kwargs: Any) -> Response:
        strict_body(request, _NO_FIELDS, name_unknown=True)
        integration = lifecycle.disconnect_integration(self.tenant, self.integration_id())
        return Response(IntegrationSerializer(self._view(integration)).data)
