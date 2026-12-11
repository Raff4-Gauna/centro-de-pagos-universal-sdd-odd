"""The representation of the provider catalog (RF-INT-01, AC-INT-27; design.md §6.1).

One entry per enabled provider: ``{provider_code, display_name, environments[], capabilities[],
fields: {credentials[], configuration[], branch_link[]}}``. Each field is the adapter's
``FieldSpec`` as it declares it, in declared order (SPEC-03 RF-ENG-06): name, type, label, required,
secret, help text, ``pattern``, ``max_length``, ``choices``, ``min_value``, ``max_value`` and
``decimal_places``. It describes a form: it never carries a value of any integration (C-06).

- ``environments`` and ``capabilities`` are their values, sorted: a ``frozenset`` has no order.
- ``min_value``/``max_value`` are an integer on an ``integer`` field and a string on a ``decimal``
  one (``format(value, "f")``: never ``float``, never an exponent, C-02); ``null`` when undeclared.

``provider_entry(adapter_cls)`` builds the entry from the class attributes alone: no instance, no
decryption, no network (design.md §3.6). Comments instead of docstrings on the serializers:
drf-spectacular would publish a docstring as the component's description.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    FieldSection,
    FieldSpec,
    FieldType,
    ProviderEnvironment,
)


def _bound(value: int | Decimal | None) -> int | str | None:
    if isinstance(value, Decimal):
        return format(value, "f")
    return value


def _field(spec: FieldSpec) -> dict[str, Any]:
    return {
        "name": spec.name,
        "type": spec.type.value,
        "label": spec.label,
        "required": spec.required,
        "secret": spec.secret,
        "help_text": spec.help_text,
        "pattern": spec.pattern,
        "max_length": spec.max_length,
        "choices": list(spec.choices),
        "min_value": _bound(spec.min_value),
        "max_value": _bound(spec.max_value),
        "decimal_places": spec.decimal_places,
    }


def provider_entry(adapter_cls: type[BaseAdapter]) -> dict[str, Any]:
    """The catalog entry of ``adapter_cls``, from its class attributes only."""
    schema = adapter_cls.field_schema
    return {
        "provider_code": adapter_cls.provider_code,
        "display_name": adapter_cls.display_name,
        "environments": sorted(environment.value for environment in adapter_cls.environments),
        "capabilities": sorted(capability.value for capability in adapter_cls.capabilities),
        "fields": {
            section.value: [_field(spec) for spec in getattr(schema, section.value)]
            for section in FieldSection
        },
    }


@extend_schema_field(
    {
        "oneOf": [{"type": "integer"}, {"type": "string", "format": "decimal"}],
        "nullable": True,
        "description": "Entero en un campo integer; texto decimal en un campo decimal.",
    }
)
class FieldBoundField(serializers.Field[Any, Any, Any, Any]):
    def to_representation(self, value: Any) -> Any:
        return value


# One field the adapter asks for, exactly as it declares it. Never a value.
# Built in get_fields(): "label", "required" and "help_text" as class attributes would shadow
# those of Field itself.
class FieldSpecSerializer(serializers.Serializer[dict[str, Any]]):
    class Meta:
        ref_name = "ProviderFieldSpec"

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        return {
            "name": serializers.CharField(read_only=True),
            "type": serializers.ChoiceField(
                choices=[kind.value for kind in FieldType], read_only=True
            ),
            "label": serializers.CharField(read_only=True),
            "required": serializers.BooleanField(read_only=True),
            "secret": serializers.BooleanField(
                read_only=True,
                help_text="Un campo secreto no se devuelve nunca después de guardarlo.",
            ),
            "help_text": serializers.CharField(read_only=True, allow_blank=True),
            "pattern": serializers.CharField(
                read_only=True,
                allow_null=True,
                help_text="Expresión regular que el valor completo tiene que cumplir (fullmatch).",
            ),
            "max_length": serializers.IntegerField(read_only=True, allow_null=True),
            "choices": serializers.ListField(child=serializers.CharField(), read_only=True),
            "min_value": FieldBoundField(read_only=True),
            "max_value": FieldBoundField(read_only=True),
            "decimal_places": serializers.IntegerField(read_only=True, allow_null=True),
        }


# The fields of the three sections, in declared order.
class ProviderFieldsSerializer(serializers.Serializer[dict[str, Any]]):
    credentials = FieldSpecSerializer(many=True, read_only=True)
    configuration = FieldSpecSerializer(many=True, read_only=True)
    branch_link = FieldSpecSerializer(many=True, read_only=True)

    class Meta:
        ref_name = "ProviderFields"


# A provider the organization may connect now: registered and with its flag on.
# Its "fields" is added in get_fields(): a class attribute would hide Serializer.fields.
class ProviderSerializer(serializers.Serializer[dict[str, Any]]):
    provider_code = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)
    environments = serializers.ListField(
        child=serializers.ChoiceField(choices=[env.value for env in ProviderEnvironment]),
        read_only=True,
    )
    capabilities = serializers.ListField(
        child=serializers.ChoiceField(choices=[capability.value for capability in Capability]),
        read_only=True,
    )

    class Meta:
        ref_name = "Provider"

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        declared = super().get_fields()
        declared["fields"] = ProviderFieldsSerializer(read_only=True)
        return declared
