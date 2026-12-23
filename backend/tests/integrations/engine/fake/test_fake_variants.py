"""``fake_adapter_class``: fakes with other fixed declarations (SPEC-03 design §3.9)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Any

import pytest
from structlog.testing import capture_logs

from apps.integrations.engine import (
    Capability,
    CapabilityNotSupported,
    ChargeMethod,
    Credentials,
    DurationRange,
    EngineConfigurationError,
    FieldSchema,
    Operation,
    ProviderEnvironment,
    ProviderRef,
    ProviderRegistry,
    get_registry,
)
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import Declarations, fake_adapter_class
from apps.integrations.providers.fake.world import world
from tests.fakes.engine import registry_override
from tests.integrations.engine.stubs import KEY, make_context, make_request

REF = ProviderRef("fake-chg-1")

# Capability -> an operation that needs it, with arguments that would reach the hook.
NEEDS: dict[Capability, tuple[Operation, list[object]]] = {
    Capability.QR_PAYMENT: (Operation.CREATE_CHARGE, [make_request(method=ChargeMethod.QR)]),
    Capability.POS_PAYMENT: (Operation.CREATE_CHARGE, [make_request(method=ChargeMethod.POS)]),
    Capability.PAYMENT_STATUS: (Operation.GET_CHARGE, [REF]),
    Capability.CANCEL_CHARGE: (Operation.CANCEL_CHARGE, [REF, KEY]),
    Capability.REFUND: (Operation.REFUND, [REF, Decimal("10.00"), KEY]),
    Capability.WEBHOOKS: (Operation.PARSE_WEBHOOK, [b"{}"]),
    Capability.POS_MANAGEMENT: (Operation.LIST_STORES, []),
}


@pytest.mark.parametrize("missing", list(Capability))
def test_AC_ENG_16_fake_missing_each_capability_never_invokes_hook(missing: Capability) -> None:
    """It declares the other six, so only the missing one can be the reason."""
    variant = fake_adapter_class(capabilities=frozenset(Capability) - {missing})
    credentials = Credentials({"api_token": "fake-valid-1"})
    adapter = variant(replace(make_context(), credentials=credentials))
    operation, args = NEEDS[missing]
    with capture_logs() as logs, pytest.raises(CapabilityNotSupported) as caught:
        getattr(adapter, operation)(*args)
    assert (caught.value.capability, caught.value.operation) == (missing, operation)
    assert logs == []
    assert world.operations == []


def test_RF_ENG_05_variant_classes_are_fixed_and_registrable() -> None:
    declared: Declarations = {
        "provider_code": "other_fake",
        "display_name": "Otro",
        "environments": frozenset({ProviderEnvironment.TEST}),
        "capabilities": frozenset(),
        "field_schema": FieldSchema(),
        "field_migrations": MappingProxyType({}),
        "supported_currencies": frozenset({"USD"}),
        "charge_expiration": DurationRange(timedelta(minutes=1), timedelta(minutes=2)),
        "list_limit": 3,
        "webhook_max_age": timedelta(minutes=1),
        "qr_requires_pos_ref": True,
    }
    assert declared.keys() == Declarations.__annotations__.keys()
    before = {name: getattr(FakeAdapter, name) for name in declared}
    variant = fake_adapter_class(**declared)
    assert {name: getattr(variant, name) for name in declared} == declared
    assert {name: getattr(FakeAdapter, name) for name in declared} == before
    assert fake_adapter_class(**declared) is not variant
    with registry_override(FakeAdapter, variant):
        assert get_registry().get("other_fake") is variant
        assert get_registry().get("fake") is FakeAdapter


def test_RF_ENG_05_variant_is_validated_by_the_registry() -> None:
    blind = fake_adapter_class(capabilities=frozenset({Capability.QR_PAYMENT}))
    with pytest.raises(EngineConfigurationError, match="requires payment_status"):
        ProviderRegistry().register(blind)


def test_RF_ENG_05_unknown_declaration_is_rejected() -> None:
    typo: Any = {"capability": frozenset(Capability)}
    with pytest.raises(TypeError, match="not a declaration of the fake: capability"):
        fake_adapter_class(**typo)
