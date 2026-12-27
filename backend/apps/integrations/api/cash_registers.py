"""``/api/cash-registers/``: the cash registers ("Cajas") of the organization (RF-INT-09).

A ``TenantViewSet`` of SPEC-02: ``X-Organization-Id`` names the organization and the resolution
checks the membership and reads the role on every request. ``list`` and ``retrieve`` are
``cash_register.read``: every role, also with the organization suspended (RN-INT-25, AC-INT-17,
AC-INT-21).

- ``GET /api/cash-registers/`` lists active and inactive registers alike, each with ``is_active``
  and ``is_usable``, or only those of ``?branch_id``, ``?integration_id`` and
  ``?is_active=true|false``; paginated as the other lists (``HubPageNumberPagination``). A filter
  that names a ``Branch`` or an integration of another organization is ``404 not_found``, the body
  of one that does not exist (design.md §6.1).
- ``GET /api/cash-registers/{id}/``: one register, active or not. One of another organization and
  one that does not exist are the same ``404 not_found`` (RN-INT-09, AC-INT-20); the route uses the
  ``uuid`` converter (design.md §7), so an id that is not a UUID never reaches the view.

Each register is the representation of design.md §6.5, with the ``is_usable`` the backend computes
(RN-INT-26) and its ``allowed_actions`` (``api/serializers/cash_registers.py``).

- ``POST /api/cash-registers/`` (T-INT-40, design.md §4.6): ``cash_register.create``. The body is
  strict and only its two ids are read here; the rest, and the call to the provider that ``create``
  and ``import`` need, is ``services/create_cash_register.py``. ``201 CashRegister``.

- ``PATCH /api/cash-registers/{id}/`` (T-INT-19): ``{name}``, ``cash_register.update``. Renaming
  never changes the provider's point of sale (design.md §4.6). ``409 conflict`` if the name is used
  by an active register of the same ``Branch`` + integration (Q-413 a)).
- ``POST /api/cash-registers/{id}/deactivate/`` and ``/reactivate/`` (T-INT-19):
  ``cash_register.deactivate``/``reactivate``. No body; ``409 invalid_transition`` when the state
  does not admit the action; reactivating onto a taken name is ``400 validation_error`` with
  ``name``: ``taken``. Neither calls the provider (``services/cash_registers.py``).

They are owner and admin, ``WRITE`` (``403`` for operator and viewer, AC-INT-21; ``409
organization_suspended``, AC-INT-17), and answer the ``CashRegister`` read again after the change,
with its ``is_usable``. The body of ``PATCH`` is validated by the service, strictly (an unknown key
is ``unknown_field``); ``CashRegisterUpdateSerializer`` documents it for the contract only. Each
action is mounted in ``urls.py`` with ``as_view``, not with ``@action``: see
``api/integration_actions.py``.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.api.pagination import HubPageNumberPagination
from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.integrations.api.base import (
    INTEGRATIONS_TAG,
    LOOKUP,
    NOT_FOUND,
    ORGANIZATION_REQUIRED,
    problem,
)
from apps.integrations.api.integration_actions import refuse_unstorable_keys, strict_body
from apps.integrations.api.serializers.branch_links import BranchLinkIdsSerializer
from apps.integrations.api.serializers.cash_registers import (
    CashRegisterCreateSerializer,
    CashRegisterListQuerySerializer,
    CashRegisterSerializer,
    cash_register_view,
)
from apps.integrations.api.serializers.provider_lookup import (
    FIELD_DATA_OUTDATED,
    PROVIDER_NOT_REGISTERED,
    PROVIDER_UNAVAILABLE,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.models.cash_register import NAME_MAX_LENGTH
from apps.integrations.selectors.cash_registers import (
    CASH_REGISTER_NOT_FOUND,
    get_cash_register,
    list_cash_registers,
)
from apps.integrations.services import cash_registers as services
from apps.integrations.services.create_cash_register import create_cash_register
from apps.tenancy.api.base import ORGANIZATION_BUSY_RESPONSE, TenantViewSet

CASH_REGISTER_ID = OpenApiParameter(
    name=LOOKUP, type=OpenApiTypes.UUID, location=OpenApiParameter.PATH, description="La caja."
)

_LIST_BAD_REQUEST = problem(
    "code: validation_error (branch_id o integration_id que no es un UUID, is_active que no es "
    "true ni false) · organization_required"
)
_FILTER_NOT_FOUND = problem(
    "code: not_found (la sucursal o la integración del filtro no existe o es de otra "
    "organización: el mismo cuerpo) · organization_not_found"
)
_FORBIDDEN = problem("code: forbidden (solo owner y admin editan, desactivan o reactivan una caja)")
_SUSPENDED = "organization_suspended (la organización está suspendida)"
_UPDATE_BAD_REQUEST = problem(
    "code: validation_error (unknown_field si el cuerpo trae otra clave, como provider_ref o "
    "is_active; name vacío o de más de 120 caracteres) · organization_required"
)
_UPDATE_CONFLICT = problem(
    "code: conflict (otra caja activa de la misma sucursal e integración tiene ese nombre) · "
    f"{_SUSPENDED}"
)
_ACTION_BAD_REQUEST = problem(
    "code: validation_error (name: taken, al reactivar con el nombre de otra caja activa de la "
    "misma sucursal e integración) · organization_required"
)
_TRANSITION = problem(
    f"code: invalid_transition (desactivar una inactiva o reactivar una activa) · {_SUSPENDED}"
)
_CREATE_FIELDS = frozenset({"branch_id", "integration_id", "name", "mode", "provider_ref"})
_CREATE_BAD_REQUEST = problem(
    "code: validation_error (unknown_field si el cuerpo trae otra clave; name vacío, de más de 120 "
    "caracteres o sin nada que mandar al proveedor; mode not_available si el proveedor no admite "
    "ese modo o el vínculo no tiene Store; provider_ref invalid si no está entre los POS del "
    "Store) · organization_required"
)
_CREATE_FORBIDDEN = problem("code: forbidden (solo owner y admin crean una caja)")
_CREATE_NOT_FOUND = problem(
    "code: not_found (la sucursal o la integración no existe o es de otra organización: el mismo "
    "cuerpo) · organization_not_found"
)
_CREATE_CONFLICT = problem(
    "code: resource_inactive (con reason: integration_inactive o branch_inactive) · "
    "branch_link_required (con reason: missing o inactive) · conflict (otra caja activa de la "
    "misma sucursal e integración tiene ese nombre, o el POS ya está en otra caja, también "
    f"inactiva) · {PROVIDER_NOT_REGISTERED} · capability_not_supported · {FIELD_DATA_OUTDATED}, en "
    "create o import · "
    "provider_rejected (con reason: auth_invalid, "
    "provider_validation, provider_rejected, provider_not_found, too_many_resources o "
    f"pos_store_mismatch) · {_SUSPENDED}"
)
_READ = INTEGRATIONS_ACTIONS[IntegrationsAction.CASH_REGISTER_READ]


def _write_responses(bad_request: Any, conflict: Any) -> dict[Any, Any]:
    return {
        200: CashRegisterSerializer,
        (400, PROBLEM_CONTENT_TYPE): bad_request,
        (403, PROBLEM_CONTENT_TYPE): _FORBIDDEN,
        (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        (409, PROBLEM_CONTENT_TYPE): conflict,
        (503, PROBLEM_CONTENT_TYPE): ORGANIZATION_BUSY_RESPONSE,
    }


def _body(request: Request) -> Mapping[str, object]:
    body: Any = request.data
    if not isinstance(body, Mapping):
        raise ValidationError({"non_field_errors": ["El cuerpo tiene que ser un objeto."]})
    refuse_unstorable_keys(body)
    return body


# The body of PATCH /api/cash-registers/{id}/, for the contract: the service validates it.
class CashRegisterUpdateSerializer(serializers.Serializer[dict[str, Any]]):
    name = serializers.CharField(
        required=False,
        max_length=NAME_MAX_LENGTH,
        help_text="Renombrar no cambia el punto de venta del proveedor.",
    )

    class Meta:
        ref_name = "CashRegisterUpdate"


class CashRegisterViewSet(TenantViewSet):
    serializer_class = CashRegisterSerializer
    pagination_class = HubPageNumberPagination
    lookup_url_kwarg = LOOKUP
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "list": _READ,
        "retrieve": _READ,
        "create": INTEGRATIONS_ACTIONS[IntegrationsAction.CASH_REGISTER_CREATE],
        "partial_update": INTEGRATIONS_ACTIONS[IntegrationsAction.CASH_REGISTER_UPDATE],
        "deactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.CASH_REGISTER_DEACTIVATE],
        "reactivate": INTEGRATIONS_ACTIONS[IntegrationsAction.CASH_REGISTER_REACTIVATE],
    }

    def _cash_register_id(self) -> uuid.UUID:
        """The id of the URL; the ``uuid`` converter already parsed it."""
        value = self.kwargs.get(LOOKUP)
        if not isinstance(value, uuid.UUID):  # a route mounted without the converter
            raise NotFound(CASH_REGISTER_NOT_FOUND)
        return value

    def _respond(self, cash_register_id: uuid.UUID, code: int = status.HTTP_200_OK) -> Response:
        """The register as it stays, read again with what ``is_usable`` needs."""
        ctx = self.tenant
        register = get_cash_register(ctx, cash_register_id)
        data = self.get_serializer(cash_register_view(register, ctx)).data
        return Response(data, status=code)

    @extend_schema(
        operation_id="cash_registers_list",
        summary="Las cajas de la organización activa, con si admiten cobros nuevos",
        tags=[INTEGRATIONS_TAG],
        parameters=[CashRegisterListQuerySerializer],
        responses={
            200: CashRegisterSerializer(many=True),
            (400, PROBLEM_CONTENT_TYPE): _LIST_BAD_REQUEST,
            (404, PROBLEM_CONTENT_TYPE): _FILTER_NOT_FOUND,
        },
    )
    def list(self, request: Request) -> Response:
        query = CashRegisterListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        ctx = self.tenant
        page = self.paginate_queryset(list_cash_registers(ctx, **query.filters()))
        views = [cash_register_view(register, ctx) for register in page or []]
        return self.get_paginated_response(self.get_serializer(views, many=True).data)

    @extend_schema(
        operation_id="cash_registers_create",
        summary="Crea una caja de una sucursal sobre una integración",
        description=(
            "Exige un vínculo activo de la sucursal con la integración. Con mode create o import "
            "llama al proveedor antes de guardar; si el proveedor lo rechaza o no responde, no se "
            "guarda nada. Repetir un create que falló no duplica el punto de venta."
        ),
        tags=[INTEGRATIONS_TAG],
        request=CashRegisterCreateSerializer,
        responses={
            201: CashRegisterSerializer,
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
        register = create_cash_register(
            self.tenant,
            branch_id=ids.validated_data["branch_id"],
            integration_id=ids.validated_data["integration_id"],
            name=payload.get("name"),
            mode=payload.get("mode"),
            provider_ref=payload.get("provider_ref"),
        )
        return self._respond(register.pk, status.HTTP_201_CREATED)

    @extend_schema(
        operation_id="cash_registers_retrieve",
        summary="Una caja, activa o no, con si admite cobros nuevos",
        tags=[INTEGRATIONS_TAG],
        parameters=[CASH_REGISTER_ID],
        responses={
            200: CashRegisterSerializer,
            (400, PROBLEM_CONTENT_TYPE): ORGANIZATION_REQUIRED,
            (404, PROBLEM_CONTENT_TYPE): NOT_FOUND,
        },
    )
    def retrieve(self, request: Request, **kwargs: Any) -> Response:
        ctx = self.tenant
        register = get_cash_register(ctx, self._cash_register_id())
        return Response(self.get_serializer(cash_register_view(register, ctx)).data)

    @extend_schema(
        operation_id="cash_registers_partial_update",
        summary="Renombra una caja, activa o no",
        description="El punto de venta del proveedor no cambia.",
        tags=[INTEGRATIONS_TAG],
        parameters=[CASH_REGISTER_ID],
        request=CashRegisterUpdateSerializer,
        responses=_write_responses(_UPDATE_BAD_REQUEST, _UPDATE_CONFLICT),
    )
    def partial_update(self, request: Request, **kwargs: Any) -> Response:
        register = services.update_cash_register(
            self.tenant, self._cash_register_id(), _body(request)
        )
        return self._respond(register.pk)

    @extend_schema(
        operation_id="cash_registers_deactivate",
        summary="Desactiva una caja (no se borra nunca)",
        description="Deja de admitir cobros nuevos. No llama al proveedor.",
        tags=[INTEGRATIONS_TAG],
        parameters=[CASH_REGISTER_ID],
        request=None,
        responses=_write_responses(ORGANIZATION_REQUIRED, _TRANSITION),
    )
    def deactivate(self, request: Request, **kwargs: Any) -> Response:
        return self._respond(services.deactivate(self.tenant, self._cash_register_id()).pk)

    @extend_schema(
        operation_id="cash_registers_reactivate",
        summary="Reactiva una caja inactiva",
        description=(
            "Es la misma caja, con su punto de venta, sin llamar al proveedor. No exige que la "
            "sucursal, el vínculo ni la integración estén activos; mientras no lo estén, no admite "
            "cobros nuevos."
        ),
        tags=[INTEGRATIONS_TAG],
        parameters=[CASH_REGISTER_ID],
        request=None,
        responses=_write_responses(_ACTION_BAD_REQUEST, _TRANSITION),
    )
    def reactivate(self, request: Request, **kwargs: Any) -> Response:
        return self._respond(services.reactivate(self.tenant, self._cash_register_id()).pk)
