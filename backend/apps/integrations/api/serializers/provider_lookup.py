"""What the lists of the provider answer (design.md §6.1, §6.2): ``[{ref, name}]`` and its problems.

Shared by ``provider-stores`` and, with T-INT-40, ``provider-pos``.
"""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.integrations.api.base import problem

LOOKUP_CONFLICT = problem(
    "code: capability_not_supported (el proveedor no administra Stores ni POS) · "
    "integration_without_credentials (desconectada) · provider_rejected (con reason: "
    "auth_invalid, provider_validation, provider_rejected, provider_not_found o "
    "too_many_resources)"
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
