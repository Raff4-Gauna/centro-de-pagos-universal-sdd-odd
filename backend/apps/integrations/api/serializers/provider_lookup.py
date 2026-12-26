"""What the lists of the provider answer (design.md §6.1, §6.2): ``[{ref, name}]`` and its problems.

Shared by ``provider-stores`` and ``provider-pos``. ``FIELD_DATA_OUTDATED`` is how the contract of
every operation that builds the provider's context names that ``409`` (design.md §12.4, Q-457 a)),
and ``PROVIDER_NOT_REGISTERED``, how every operation that needs the adapter names its own
(design.md §6.2, Q-422 a)).
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.integrations.api.base import problem

FIELD_DATA_OUTDATED = (
    "field_data_outdated (los datos guardados de la integración no son compatibles con la "
    "versión actual del proveedor: se edita la configuración y, si sigue, se reemplazan las "
    "credenciales; el cuerpo es siempre el mismo)"
)
PROVIDER_NOT_REGISTERED = (
    "provider_not_registered (el proveedor de la integración ya no está disponible en el Hub; el "
    "cuerpo es siempre el mismo)"
)
LOOKUP_CONFLICT = problem(
    f"code: {PROVIDER_NOT_REGISTERED} · capability_not_supported (el proveedor no administra "
    "Stores ni POS) · "
    f"integration_without_credentials (desconectada) · {FIELD_DATA_OUTDATED} · "
    "provider_rejected (con reason: auth_invalid, provider_validation, provider_rejected, "
    "provider_not_found o too_many_resources)"
)
LOOKUP_THROTTLED = problem(
    "code: throttled (demasiadas lecturas del proveedor en esta integración; con Retry-After)"
)
PROVIDER_UNAVAILABLE = problem(
    "code: provider_unavailable (el proveedor no respondió o su respuesta no es clara; con "
    "Retry-After) · organization_busy (con Retry-After)"
)


# One Store or POS of the provider's account.
class ProviderResourceSerializer(serializers.Serializer[Any]):
    ref = serializers.CharField(read_only=True, help_text="Referencia en el proveedor.")
    name = serializers.CharField(read_only=True, help_text="Nombre en el proveedor.")

    class Meta:
        ref_name = "ProviderResource"
