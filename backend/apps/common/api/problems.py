"""The ``application/problem+json`` envelope of every API error (RFC 9457, RN-PLT-15, Q-036).

Pure (no Django, no DRF): ``api/exceptions.py`` turns exceptions into ``build_problem`` calls.
Fields (design.md §3.2.4, §6.2): ``type`` (``urn:hub:problem:<code>``), ``title`` (fixed per code),
``status``, ``code``, ``detail`` (never on a 5xx), ``request_id``, for ``validation_error``
only, ``errors[]`` of ``field``/``code``/``message`` and, for the codes that refine themselves,
``reason`` (``invitation_invalid``, SPEC-02 design.md §6): a closed value, never the input.
``code`` is the contract: changing or removing a published one is incompatible (ADR-0005).
``detail`` and every value of ``errors[]`` go through ``writable``: an error may repeat what the
request sent, and a lone surrogate there would turn its response into a ``500`` (AC-PLT-35).

``organization_busy`` (SPEC-02 Q-230) is the ``503`` of a lock of the organization that was not
taken within ``lock_timeout``: nothing was written and the same request may be sent again after
``Retry-After`` seconds (``RETRY_AFTER_BUSY``). Its title is also the text the UI shows.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from http import HTTPStatus
from typing import Any

PROBLEM_CONTENT_TYPE = "application/problem+json"
TYPE_PREFIX = "urn:hub:problem:"
INTERNAL_ERROR = "internal_error"
NOT_FOUND = "not_found"
VALIDATION_ERROR = "validation_error"
ORGANIZATION_BUSY = "organization_busy"
RETRY_AFTER_BUSY = 2
# Code of a validation message that carries none (DRF's ValidationError default).
DEFAULT_MESSAGE_CODE = "invalid"
# What a lone surrogate (U+D800 to U+DFFF) becomes in the envelope (AC-PLT-35, Q-066).
REPLACEMENT_CHARACTER = "\ufffd"
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")

TITLES: Mapping[str, str] = {
    VALIDATION_ERROR: "Datos inválidos",
    "parse_error": "Solicitud mal formada",
    "not_authenticated": "No autenticado",
    "authentication_failed": "Autenticación fallida",
    "permission_denied": "Permiso denegado",
    NOT_FOUND: "No encontrado",
    "method_not_allowed": "Método no permitido",
    "not_acceptable": "Formato de respuesta no disponible",
    "unsupported_media_type": "Tipo de contenido no soportado",
    "throttled": "Demasiadas solicitudes",
    # SPEC-01 (design.md §6.1): codes of auth/bff/*.
    "rate_limited": "Demasiadas solicitudes",
    "login_disabled": "Ingreso deshabilitado",
    "google_auth_failed": "Ingreso con Google fallido",
    "login_cancelled": "Ingreso cancelado",
    "google_unavailable": "Google no disponible",
    "email_not_verified": "Email no verificado",
    "not_invited": "Sin invitación",
    "user_inactive": "Usuario desactivado",
    "identity_conflict": "Conflicto de identidad",
    # SPEC-02 (spec §11, design.md §3.5): the active organization and the role.
    "organization_required": "Falta la organización activa",
    "organization_not_found": "Organización no encontrada",
    "organization_suspended": "Organización suspendida",
    "forbidden": "Acción no permitida",
    "conflict": "Conflicto",
    "invalid_transition": "Transición inválida",
    "invitation_invalid": "Invitación inválida",
    "already_member": "Ya es miembro",
    # SPEC-02 memberships (design.md §6) and the lock of the organization (Q-230).
    "last_owner": "Último owner",
    ORGANIZATION_BUSY: "Hay otra operación en curso, probá de nuevo",
    # SPEC-04 (design.md §6.2): saving a credential set.
    "connection_test_failed": "La prueba de conexión falló",
    "account_already_connected": "Cuenta ya conectada",
    "account_mismatch": "Cuenta distinta",
    # SPEC-04 (design.md §6.2, RN-INT-24): disconnecting with pending charges.
    "pending_charges": "Cobros pendientes",
    # SPEC-04 (design.md §6.2): links, registers and the lists of the provider.
    "resource_inactive": "Recurso inactivo",
    "branch_link_required": "Falta el vínculo con la integración",
    "integration_without_credentials": "Integración sin credenciales",
    "capability_not_supported": "Operación no admitida por el proveedor",
    "provider_rejected": "Rechazado por el proveedor",
    "provider_unavailable": "Proveedor no disponible",
    # SPEC-04 (design.md §12.4, Q-457 a)): stored data that can't be carried to the current schema.
    "field_data_outdated": "Datos de la integración desactualizados",
    # SPEC-04 (design.md §6.2, Q-422 a)): the provider of the integration is out of the registry.
    "provider_not_registered": "Proveedor no registrado",
    INTERNAL_ERROR: "Error interno",
}


def _title(code: str, status: int) -> str:
    if code in TITLES:
        return TITLES[code]
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"


def build_problem(
    *,
    code: str,
    status: int,
    request_id: str | None,
    detail: str | None = None,
    errors: list[dict[str, str]] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """The envelope; ``detail`` is dropped from any 5xx, whatever the caller passed."""
    problem: dict[str, Any] = {
        "type": TYPE_PREFIX + code,
        "title": _title(code, status),
        "status": status,
        "code": code,
    }
    if detail and status < HTTPStatus.INTERNAL_SERVER_ERROR:
        problem["detail"] = writable(detail)
    problem["request_id"] = request_id
    if errors is not None:
        problem["errors"] = [
            {key: writable(value) for key, value in item.items()} for item in errors
        ]
    if reason is not None:
        problem["reason"] = reason
    return problem


def writable(text: str) -> str:
    """``text`` with U+FFFD in place of each lone surrogate, the only characters UTF-8 can't write.

    JSON carries one escaped (``\\ud800``), so a request may bring it in a field name or a
    value; DRF's renderer writes UTF-8 and would fail on an error that repeats it (SPEC-00
    AC-PLT-35, Q-066). U+0000 stays: JSON writes it escaped.
    """
    return _LONE_SURROGATE.sub(REPLACEMENT_CHARACTER, text)


def validation_errors(detail: object, non_field_key: str) -> list[dict[str, str]]:
    """``errors[]`` from the details of a validation error.

    ``detail`` is a message (a ``str``, its ``code`` attribute if it has one, like DRF's
    ``ErrorDetail``), a list of them or a mapping of field to either, nested for nested
    serializers. Keys join with ``.``; a list item that holds fields adds its index
    (``items.0.amount``). A message outside any field goes under ``non_field_key``.
    """
    return [
        {"field": field or non_field_key, "code": code, "message": message}
        for field, code, message in _flatten(detail, None)
    ]


def _join(field: str | None, key: object) -> str:
    return str(key) if field is None else f"{field}.{key}"


def _flatten(detail: object, field: str | None) -> Iterator[tuple[str | None, str, str]]:
    if isinstance(detail, Mapping):
        for key, value in detail.items():
            yield from _flatten(value, _join(field, key))
    elif isinstance(detail, list | tuple):
        for index, item in enumerate(detail):
            nested = isinstance(item, Mapping | list | tuple)
            yield from _flatten(item, _join(field, index) if nested else field)
    else:
        code = getattr(detail, "code", None) or DEFAULT_MESSAGE_CODE
        yield field, str(code), str(detail)
