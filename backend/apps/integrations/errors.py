"""API errors of SPEC-04 (design.md §6.2). The closed values they carry are ``domain/errors.py``.

Reused, not redefined (design.md §6.2, "Reutilizados"): ``409 invalid_transition`` is SPEC-02's
``InvalidTransition`` (``apps.tenancy.errors``), the same ``code`` and fixed ``detail``;
``404 not_found`` and ``400 validation_error`` are DRF's ``NotFound`` and ``ValidationError``,
rendered as ``application/problem+json`` by the platform's handler. A ``detail`` never names an
integration, its account nor anything the client sent (RN-INT-09).

Saving a credential set (create, replace, reactivate; RN-INT-19, RN-INT-22) adds
``400 connection_test_failed`` with its closed ``reason``, ``409 account_already_connected`` and
``409 account_mismatch``, all with a constant body: never the organization, the integration nor
the account that holds the account (Q-403). ``409 conflict`` is a name taken at create (§4.1). The
same ``409 conflict`` answers a reactivation whose integration changed while its set was tested
(§4.3). ``409 pending_charges`` is ``services/integration_lifecycle.py::PendingCharges``; the codes
of §6.2 about links, registers and provider lookups arrive with their tasks.
"""

from __future__ import annotations

from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, NotFound, ValidationError

from apps.integrations.domain.errors import ConnectionTestFailedReason, RejectCode
from apps.tenancy.errors import InvalidTransition

__all__ = [
    "INTEGRATION_NOT_FOUND",
    "AccountAlreadyConnected",
    "AccountMismatch",
    "ConnectionTestFailed",
    "IntegrationChangedMeanwhile",
    "IntegrationNameConflict",
    "InvalidTransition",
    "credentials_required",
    "integration_not_found",
    "name_taken",
    "save_rejected",
]

INTEGRATION_NOT_FOUND = "La integración no existe."
NAME_TAKEN = "Ya hay una integración activa con ese nombre."
CREDENTIALS_REQUIRED = "Para reactivar una integración desconectada hay que cargar credenciales."
TAKEN, REQUIRED = "taken", "required"


def integration_not_found() -> NotFound:
    """The same ``404`` for one of another organization and one that does not exist."""
    return NotFound(INTEGRATION_NOT_FOUND)


def name_taken() -> ValidationError:
    """Reactivating onto a name used by an active integration (Q-426): ``name``: ``taken``."""
    return ValidationError({"name": [ErrorDetail(NAME_TAKEN, code=TAKEN)]})


def credentials_required() -> ValidationError:
    """Reactivating a disconnected integration without a new set (spec §10, design.md §6.1)."""
    return ValidationError({"credentials": [ErrorDetail(CREDENTIALS_REQUIRED, code=REQUIRED)]})


class IntegrationNameConflict(APIException):
    """``409 conflict``: creating onto a name used by an active integration (§4.1, Q-426)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = NAME_TAKEN


class IntegrationChangedMeanwhile(APIException):
    """``409 conflict``: another write won while the new set was tested (§4.3); nothing saved."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "La integración cambió mientras se probaban las credenciales; revisala."


class ConnectionTestFailed(APIException):
    """``400 connection_test_failed`` with its closed ``reason`` (RN-INT-22, design.md §6.2)."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = RejectCode.CONNECTION_TEST_FAILED.value
    default_detail = "La prueba de conexión con el proveedor falló; no se guardó nada."

    def __init__(self, reason: ConnectionTestFailedReason) -> None:
        super().__init__()
        self.problem_reason = ConnectionTestFailedReason(reason).value


class AccountAlreadyConnected(APIException):
    """``409 account_already_connected``: constant, it never says where (RN-INT-19, Q-403)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = RejectCode.ACCOUNT_ALREADY_CONNECTED.value
    default_detail = "Esa cuenta del proveedor ya está conectada."


class AccountMismatch(APIException):
    """``409 account_mismatch``: the test returned another account (RN-INT-19, Q-427)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = RejectCode.ACCOUNT_MISMATCH.value
    default_detail = "Las credenciales son de otra cuenta del proveedor."


def save_rejected(code: RejectCode, reason: str | None) -> APIException:
    """The error of a ``Reject`` of ``domain/connection.py::decide_save``."""
    rejected = RejectCode(code)
    if rejected is RejectCode.CONNECTION_TEST_FAILED:
        return ConnectionTestFailed(ConnectionTestFailedReason(str(reason)))
    if rejected is RejectCode.ACCOUNT_ALREADY_CONNECTED:
        return AccountAlreadyConnected()
    return AccountMismatch()
