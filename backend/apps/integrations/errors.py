"""API errors of SPEC-04 (design.md §6.2). The closed values they carry are ``domain/errors.py``.

Reused, not redefined (design.md §6.2, "Reutilizados"): ``409 invalid_transition`` is SPEC-02's
``InvalidTransition`` (``apps.tenancy.errors``), the same ``code`` and fixed ``detail``;
``404 not_found`` and ``400 validation_error`` are DRF's ``NotFound`` and ``ValidationError``,
rendered as ``application/problem+json`` by the platform's handler. A ``detail`` never names an
integration, its account nor anything the client sent (RN-INT-09).

The codes of §6.2 that only the API and the provider calls raise (``connection_test_failed``,
``account_already_connected``, ``pending_charges``…) arrive with their tasks.
"""

from __future__ import annotations

from rest_framework.exceptions import ErrorDetail, NotFound, ValidationError

from apps.tenancy.errors import InvalidTransition

__all__ = [
    "INTEGRATION_NOT_FOUND",
    "InvalidTransition",
    "credentials_required",
    "integration_not_found",
    "name_taken",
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
