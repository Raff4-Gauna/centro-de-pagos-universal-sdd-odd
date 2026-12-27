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
(§4.3). ``409 pending_charges`` is ``services/integration_lifecycle.py::PendingCharges``; the
other codes of §6.2 arrive with their tasks.

Operations of a link, a register or a list of the provider (§4.6, T-INT-37): ``409
resource_inactive``, ``409 branch_link_required`` (a register only, T-INT-39), ``409
capability_not_supported``, ``409 provider_rejected`` with its closed ``reason`` and ``503
provider_unavailable`` with ``Retry-After``. A list alone adds ``409
integration_without_credentials`` (T-INT-38). ``provider_refused`` is the one translation of the
engine's errors into them: a ``reason`` of the engine outside §6.2 is never shown.

Stored data that can't be carried to the adapter's current schema version (design.md §12.4,
Q-457 a)): an operation of the API that builds the provider's context answers ``409
field_data_outdated`` (``FieldDataOutdatedConflict``), with a fixed ``detail`` that never says the
section, the versions, the ``kind``, a field nor a value. ``field_data_refused`` is the one
translation, at the boundary of the services that serve the API: ``resolve_context`` and
``provider_session`` keep raising ``FieldDataOutdated`` for SPEC-06 and SPEC-07.

An integration whose provider is out of the engine's registry (design.md §6.2, Q-422 a)): an
operation of the API that needs its adapter answers ``409 provider_not_registered``
(``ProviderNotRegisteredConflict``), with a fixed ``detail`` that never names the provider.
``selectors/catalog.py::registered_adapter`` raises it where each service looked the adapter up;
``resolve_context`` and ``provider_session`` keep raising the engine's ``ProviderNotRegistered``
for SPEC-06 and SPEC-07.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail, NotFound, ValidationError

from apps.integrations.domain.errors import (
    BranchLinkRequiredReason,
    ConnectionTestFailedReason,
    ProviderRejectedReason,
    RejectCode,
    ResourceInactiveReason,
)
from apps.integrations.domain.field_data import FieldDataOutdated
from apps.integrations.engine import (
    CapabilityNotSupported,
    ErrorReason,
    IntegrationError,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRateLimited,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.tenancy.errors import InvalidTransition

__all__ = [
    "INTEGRATION_NOT_FOUND",
    "AccountAlreadyConnected",
    "AccountMismatch",
    "BranchLinkConflict",
    "BranchLinkRequired",
    "CapabilityMissing",
    "ConnectionTestFailed",
    "CredentialsMissing",
    "FieldDataOutdatedConflict",
    "IntegrationChangedMeanwhile",
    "IntegrationNameConflict",
    "InvalidTransition",
    "OperationRejected",
    "OperationUnavailable",
    "ProviderNotRegisteredConflict",
    "ResourceInactive",
    "credentials_required",
    "field_data_refused",
    "integration_not_found",
    "name_taken",
    "provider_refused",
    "save_rejected",
]

INTEGRATION_NOT_FOUND = "La integración no existe."
NAME_TAKEN = "Ya hay una integración activa con ese nombre."
CREDENTIALS_REQUIRED = "Para reactivar una integración desconectada hay que cargar credenciales."
TAKEN, REQUIRED = "taken", "required"
PROVIDER_RETRY_AFTER = 2  # seconds, as the platform's ``organization_busy``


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


class ResourceInactive(APIException):
    """``409 resource_inactive``: a link or a register on something inactive (Q-431 b))."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "resource_inactive"
    default_detail = "La integración y la sucursal tienen que estar activas."

    def __init__(self, reason: ResourceInactiveReason) -> None:
        super().__init__()
        self.problem_reason = ResourceInactiveReason(reason).value


class BranchLinkConflict(APIException):
    """``409 conflict``: the two are already linked (Q-429) or the Store is taken (Q-432 a))."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"
    default_detail = "Esa sucursal ya tiene un vínculo con esa integración."


class BranchLinkRequired(APIException):
    """``409 branch_link_required``: a register without an active link (RN-INT-12, Q-424)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "branch_link_required"
    default_detail = "La sucursal tiene que tener un vínculo activo con esa integración."

    def __init__(self, reason: BranchLinkRequiredReason) -> None:
        super().__init__()
        self.problem_reason = BranchLinkRequiredReason(reason).value


class CapabilityMissing(APIException):
    """``409 capability_not_supported``: the provider does not manage Stores nor POS (RN-INT-23)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "capability_not_supported"
    default_detail = "El proveedor de esa integración no admite esta operación."


class CredentialsMissing(APIException):
    """``409 integration_without_credentials``: a list of the provider on a disconnected one."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "integration_without_credentials"
    default_detail = "La integración está desconectada: hay que reactivarla con credenciales."


class OperationRejected(APIException):
    """``409 provider_rejected`` with its closed ``reason`` (design.md §4.6, §6.2)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "provider_rejected"
    default_detail = "El proveedor rechazó la operación; no se guardó nada."

    def __init__(self, reason: ProviderRejectedReason) -> None:
        super().__init__()
        self.problem_reason = ProviderRejectedReason(reason).value


class OperationUnavailable(APIException):
    """``503 provider_unavailable``: down, rate limited or an ambiguous answer; no ``reason``."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "provider_unavailable"
    default_detail = "El proveedor no respondió; no se guardó nada."
    wait = PROVIDER_RETRY_AFTER  # the platform's handler sends it as Retry-After


class FieldDataOutdatedConflict(APIException):
    """``409 field_data_outdated``: the stored data can't be used in the current schema (§12.4)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "field_data_outdated"
    default_detail = (
        "Los datos guardados de esta integración no son compatibles con la versión actual del "
        "proveedor. Editá la configuración de la integración y guardala; si el aviso sigue, "
        "reemplazá sus credenciales."
    )


class ProviderNotRegisteredConflict(APIException):
    """``409 provider_not_registered``: the integration's provider is out of the registry (§6.2)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "provider_not_registered"
    default_detail = (
        "El proveedor de esta integración ya no está disponible en el Hub: no se puede operar con "
        "ella."
    )


@contextmanager
def field_data_refused() -> Iterator[None]:
    """``FieldDataOutdated`` from the block as ``FieldDataOutdatedConflict``; the rest as it came.

    The error was logged where it was raised (``field_data_outdated``). The conflict is raised
    outside the ``except`` block; the ``with`` that runs this is still handling the original, so
    its ``__context__`` is cleared as it leaves: nothing chained (C-06).
    """
    try:
        yield
    except FieldDataOutdated:
        pass
    else:
        return
    conflict = FieldDataOutdatedConflict()
    try:
        raise conflict
    finally:
        conflict.__context__ = None


_VALIDATION_REASONS = {
    ErrorReason.TOO_MANY_RESOURCES: ProviderRejectedReason.TOO_MANY_RESOURCES,
    ErrorReason.POS_STORE_MISMATCH: ProviderRejectedReason.POS_STORE_MISMATCH,
}


def provider_refused(error: IntegrationError) -> APIException:
    """The API error of an engine error in an operation of a link, a register or a list (§4.6)."""
    if isinstance(error, CapabilityNotSupported):
        return CapabilityMissing()
    if isinstance(error, (ProviderUnavailable, ProviderRateLimited, ProviderUnknown)):
        return OperationUnavailable()
    if isinstance(error, ProviderAuthError):
        return OperationRejected(ProviderRejectedReason.AUTH_INVALID)
    if isinstance(error, ProviderValidationError):
        default = ProviderRejectedReason.PROVIDER_VALIDATION
        return OperationRejected(_VALIDATION_REASONS.get(error.reason, default))
    if isinstance(error, ProviderRejected):
        return OperationRejected(ProviderRejectedReason.PROVIDER_REJECTED)
    if isinstance(error, ProviderNotFound):
        return OperationRejected(ProviderRejectedReason.PROVIDER_NOT_FOUND)
    raise error  # a webhook error here is a bug
