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
(RN-INT-26) and its ``allowed_actions`` (``api/serializers/cash_registers.py``). Creating, editing,
deactivating and reactivating arrive with their tasks (T-INT-19 and the creation one).
"""

from __future__ import annotations

import uuid
from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import NotFound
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
from apps.integrations.api.serializers.cash_registers import (
    CashRegisterListQuerySerializer,
    CashRegisterSerializer,
    cash_register_view,
)
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.integrations.selectors.cash_registers import (
    CASH_REGISTER_NOT_FOUND,
    get_cash_register,
    list_cash_registers,
)
from apps.tenancy.api.base import TenantViewSet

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
_READ = INTEGRATIONS_ACTIONS[IntegrationsAction.CASH_REGISTER_READ]


class CashRegisterViewSet(TenantViewSet):
    serializer_class = CashRegisterSerializer
    pagination_class = HubPageNumberPagination
    lookup_url_kwarg = LOOKUP
    action_specs = {  # noqa: RUF012 - read once by TenantViewSet.__init_subclass__
        "list": _READ,
        "retrieve": _READ,
    }

    def _cash_register_id(self) -> uuid.UUID:
        """The id of the URL; the ``uuid`` converter already parsed it."""
        value = self.kwargs.get(LOOKUP)
        if not isinstance(value, uuid.UUID):  # a route mounted without the converter
            raise NotFound(CASH_REGISTER_NOT_FOUND)
        return value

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
