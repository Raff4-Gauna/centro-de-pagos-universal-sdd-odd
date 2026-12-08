"""The declaration of ``FakeAdapter`` as the core reads it, through the registry (AC-ENG-09)."""

from __future__ import annotations

from decimal import Decimal

from apps.integrations.engine import (
    FieldSchema,
    FieldSpec,
    FieldType,
    ProviderEnvironment,
    get_registry,
)
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from tests.fakes.engine import registry_override


def test_AC_ENG_09_fake_schema_read_through_registry() -> None:
    with registry_override(FakeAdapter):
        fake = get_registry().get("fake")
    assert fake.display_name == "Proveedor de prueba"
    assert fake.environments == {ProviderEnvironment.TEST, ProviderEnvironment.PRODUCTION}
    token, webhook_secret = fake.field_schema.credentials
    assert token == FieldSpec(
        name="api_token",
        type=FieldType.STRING,
        label="Token de acceso",
        required=True,
        secret=True,
        help_text="Empieza con fake- y sigue con 4 a 64 letras, números o guiones.",
        pattern=r"fake-[A-Za-z0-9-]{4,64}",
    )
    assert webhook_secret == FieldSpec(
        "webhook_secret", FieldType.STRING, "Clave de avisos", required=False, secret=True
    )
    label, max_items, amount_hint = fake.field_schema.configuration
    assert label == FieldSpec(
        "statement_label", FieldType.STRING, "Texto del resumen", required=False, max_length=22
    )
    assert max_items == FieldSpec(
        "max_items",
        FieldType.INTEGER,
        "Máximo de ítems",
        required=False,
        min_value=1,
        max_value=100,
    )
    assert amount_hint == FieldSpec(
        "amount_hint",
        FieldType.DECIMAL,
        "Monto sugerido",
        required=False,
        min_value=Decimal(0),
        max_value=Decimal(100),
        decimal_places=2,
    )


def test_AC_ENG_09_schema_of_a_variant_read_through_registry() -> None:
    """Each provider has its own: the core finds the schema by code, not a common one."""
    alias = FieldSpec("alias", FieldType.STRING, "Alias", help_text="Sin espacios", pattern=r"\S+")
    schema = FieldSchema(configuration=(alias,))
    other = fake_adapter_class(provider_code="other_fake", field_schema=schema)
    with registry_override(FakeAdapter, other):
        assert get_registry().get("other_fake").field_schema.configuration == (alias,)
        assert get_registry().get("other_fake").field_schema.credentials == ()
        assert get_registry().get("fake").field_schema is FakeAdapter.field_schema
