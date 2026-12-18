"""The ``Integration`` of the contract and the filter of its listing (design.md §6.1, §6.5).

One schema for every role: the summary is always there and ``management`` is optional, so the
frontend types say it may be missing (design.md §6.5). ``api/representation.py`` decides what goes
in; these serializers only shape it. ``management`` is not ``read_only``: drf-spectacular marks
every read-only field as required, and a field that is not required is skipped when the
representation has no such key (``Field.get_attribute`` raises ``SkipField``). The schema is only
ever used for responses (``COMPONENT_SPLIT_REQUEST``), so no request component carries it.

``IntegrationListQuerySerializer`` reads ``?status=active|inactive|disconnected``; any other value
is ``400 validation_error`` on ``status``.

``IntegrationCreateSerializer`` is the body of ``POST /api/integrations/`` for the contract only:
``services/create_integration.py`` validates it against the provider's schema (design.md §4.1).
``credentials`` and ``configuration`` are ``write_only``: no response carries them. The ``201`` is
``IntegrationCreatedSerializer``: the ``Integration`` plus ``connection_test{result, reason}``, the
connection status and reason the test left saved (a rejected test saves nothing: it is ``400
connection_test_failed``, so ``result`` is only ``connected`` or ``connection_error``).

``IntegrationUpdateSerializer`` is the body of ``PATCH /api/integrations/{id}/``, for the contract
only: ``services/update_integration.py`` validates it (``environment`` is ``read_only``, Q-414 a)).

``IntegrationReactivateSerializer`` is the body of ``POST …/reactivate/``, for the contract only:
``credentials`` is optional there and the service validates it. Its ``200`` is
``IntegrationReactivatedSerializer``: ``connection_test`` is there only if a new set was tested, so
it is not required nor ``read_only``, for the same reason as ``management``.

Comments instead of docstrings on the classes: drf-spectacular would publish a docstring as the
component's description.
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.integrations.api.representation import DISCONNECT_BLOCKED_BY_PENDING_CHARGES
from apps.integrations.domain.connection import IntegrationConnectionStatus
from apps.integrations.domain.lifecycle import IntegrationStatus
from apps.integrations.engine import Capability
from apps.integrations.models.integration import NAME_MAX_LENGTH, IntegrationEnvironment

_STATUSES = [status.value for status in IntegrationStatus]
_ENVIRONMENTS = [environment.value for environment in IntegrationEnvironment]
_TEST_RESULTS = [
    IntegrationConnectionStatus.CONNECTED.value,
    IntegrationConnectionStatus.CONNECTION_ERROR.value,
]


# A secret field of the set: its name and that it is configured. Never its value.
class SecretFieldSerializer(serializers.Serializer[dict[str, Any]]):
    name = serializers.CharField(read_only=True)
    configured = serializers.BooleanField(read_only=True)

    class Meta:
        ref_name = "IntegrationSecretField"


# What may be shown of the credential set: the public fields in full, of each secret one only that
# it is configured, and the date of the last update of the set.
class IntegrationCredentialsSerializer(serializers.Serializer[dict[str, Any]]):
    public_fields = serializers.DictField(
        read_only=True, help_text="Campos no secretos de las credenciales, completos."
    )
    secret_fields = SecretFieldSerializer(many=True, read_only=True)
    updated_at = serializers.DateTimeField(
        read_only=True, help_text="Fecha de la última actualización de las credenciales."
    )

    class Meta:
        ref_name = "IntegrationCredentials"


# Only for owner and admin (integration.read_detail).
class IntegrationManagementSerializer(serializers.Serializer[dict[str, Any]]):
    connection_reason = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Motivo normalizado de la última verificación fallida; null si no falló.",
    )
    connection_checked_at = serializers.DateTimeField(read_only=True, allow_null=True)
    account_id = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Identificador de la cuenta del proveedor; null mientras no se conoce.",
    )
    account_unconfirmed = serializers.BooleanField(
        read_only=True,
        help_text="Las credenciales se guardaron sin una prueba que confirmara la cuenta.",
    )
    configuration = serializers.DictField(
        read_only=True, help_text="Configuración no secreta, según el esquema del proveedor."
    )
    credentials = IntegrationCredentialsSerializer(
        read_only=True,
        allow_null=True,
        help_text="null si la integración no tiene credenciales (desconectada).",
    )
    webhook_route_key = serializers.CharField(
        read_only=True,
        help_text=(
            "Identificador de ruteo de webhooks, parte de la URL que se pega en el panel del "
            "proveedor. No es una credencial: no autentica."
        ),
    )
    disconnect_blocked_reason = serializers.ChoiceField(
        choices=[DISCONNECT_BLOCKED_BY_PENDING_CHARGES],
        read_only=True,
        allow_null=True,
        help_text=(
            "Por qué no se puede desconectar ahora: pending_charges si tiene cobros pendientes; "
            "null si nada lo impide o si ya está desconectada."
        ),
    )
    created_at = serializers.DateTimeField(read_only=True)
    created_by_id = serializers.UUIDField(read_only=True)
    deactivated_at = serializers.DateTimeField(read_only=True, allow_null=True)
    disconnected_at = serializers.DateTimeField(read_only=True, allow_null=True)

    class Meta:
        ref_name = "IntegrationManagement"


# One integration of the active organization. "management" only for owner and admin.
class IntegrationSerializer(serializers.Serializer[dict[str, Any]]):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    provider_code = serializers.CharField(read_only=True)
    provider_display_name = serializers.CharField(read_only=True)
    environment = serializers.ChoiceField(choices=_ENVIRONMENTS, read_only=True)
    status = serializers.ChoiceField(choices=_STATUSES, read_only=True)
    connection_status = serializers.ChoiceField(
        choices=[status.value for status in IntegrationConnectionStatus], read_only=True
    )
    capabilities = serializers.ListField(
        child=serializers.ChoiceField(choices=[capability.value for capability in Capability]),
        read_only=True,
        help_text="Vacía si el proveedor ya no está registrado.",
    )
    provider_available = serializers.BooleanField(
        read_only=True,
        help_text=(
            "Si el proveedor está registrado y habilitado. Si no, la integración se sigue viendo "
            "pero no admite cobros nuevos."
        ),
    )
    allowed_actions = serializers.ListField(
        child=serializers.CharField(),
        read_only=True,
        help_text="Acciones sobre la integración que el rol y su estado permiten ahora.",
    )
    management = IntegrationManagementSerializer(
        required=False,
        help_text="Solo para owner y admin: para operator y viewer la clave no existe.",
    )

    class Meta:
        ref_name = "Integration"


# The body of POST /api/integrations/, for the contract: the service validates it.
class IntegrationCreateSerializer(serializers.Serializer[dict[str, Any]]):
    provider_code = serializers.CharField(
        help_text="Un proveedor habilitado del catálogo (GET /api/integration-providers/)."
    )
    name = serializers.CharField(max_length=NAME_MAX_LENGTH)
    environment = serializers.ChoiceField(
        choices=_ENVIRONMENTS, help_text="Uno de los ambientes que declara el proveedor."
    )
    credentials = serializers.DictField(
        write_only=True,
        help_text=(
            "Los campos de credenciales que pide el proveedor. Nunca vuelven en una respuesta: "
            "de un secreto solo se informa que está configurado."
        ),
    )
    configuration = serializers.DictField(
        write_only=True,
        required=False,
        help_text="Configuración no secreta, según el esquema del proveedor.",
    )

    class Meta:
        ref_name = "IntegrationCreate"


# The body of PATCH /api/integrations/{id}/: the name and the whole configuration; no credentials.
class IntegrationUpdateSerializer(serializers.Serializer[dict[str, Any]]):
    name = serializers.CharField(required=False, max_length=NAME_MAX_LENGTH)
    configuration = serializers.DictField(
        required=False,
        help_text=(
            "La configuración completa, según el esquema del proveedor: reemplaza la guardada. "
            "Editarla no prueba la conexión."
        ),
    )

    class Meta:
        ref_name = "IntegrationUpdate"


# What the connection test of a save left: the status and reason stored with the integration.
class ConnectionTestSerializer(serializers.Serializer[dict[str, Any]]):
    result = serializers.ChoiceField(choices=_TEST_RESULTS, read_only=True)
    reason = serializers.CharField(
        read_only=True,
        allow_null=True,
        help_text="Motivo normalizado si no se pudo verificar la conexión; null si conectó.",
    )

    class Meta:
        ref_name = "ConnectionTest"


# A created integration: the Integration plus what its connection test answered.
class IntegrationCreatedSerializer(IntegrationSerializer):
    connection_test = ConnectionTestSerializer(read_only=True)

    class Meta:
        ref_name = "IntegrationCreated"


# The body of POST /api/integrations/{id}/reactivate/: only a disconnected one takes credentials.
class IntegrationReactivateSerializer(serializers.Serializer[dict[str, Any]]):
    credentials = serializers.DictField(
        write_only=True,
        required=False,
        help_text=(
            "El juego completo de credenciales, de la misma cuenta: obligatorio si la integración "
            "está desconectada; en cualquier otro estado se rechaza. Nunca vuelve en una respuesta."
        ),
    )

    class Meta:
        ref_name = "IntegrationReactivate"


# A reactivated integration: plus what its connection test answered, if it took a new set.
class IntegrationReactivatedSerializer(IntegrationSerializer):
    connection_test = ConnectionTestSerializer(
        required=False, help_text="Solo si se reactivó con credenciales nuevas."
    )

    class Meta:
        ref_name = "IntegrationReactivated"


class _StatusField(serializers.ChoiceField):
    """``invalid`` without the value: DRF's own message quotes it (RN-INT-04, Q-443 a))."""

    def to_internal_value(self, data: Any) -> Any:
        if data not in self.choices:
            raise serializers.ValidationError("El valor de este campo no es válido.", "invalid")
        return super().to_internal_value(data)


# The filter of GET /api/integrations/.
class IntegrationListQuerySerializer(serializers.Serializer[dict[str, Any]]):
    status = _StatusField(
        choices=_STATUSES,
        required=False,
        help_text="Solo las integraciones en ese estado de actividad; sin el parámetro: todas.",
    )

    def status_filter(self) -> IntegrationStatus | None:
        status = self.validated_data.get("status")
        return None if status is None else IntegrationStatus(status)
