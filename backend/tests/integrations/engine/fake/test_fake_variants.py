"""``fake_adapter_class``: fakes with other fixed declarations (SPEC-03 design §3.9)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from structlog.testing import capture_logs

from apps.integrations.engine import (
    Capability,
    CapabilityNotSupported,
    ChargeMethod,
    DurationRange,
    EngineConfigurationError,
    FieldSchema,
    Operation,
    ProviderEnvironment,
    ProviderRegistry,
    get_registry,
)
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import Declarations, fake_adapter_class
from apps.integrations.providers.fake.world import world
from tests.fakes.engine import registry_override
from tests.integrations.engine.stubs import make_context, make_request

# Capability -> an operation that needs it. The arguments don't matter: it is checked first.
NEEDS: dict[Capability, tuple[Operation, list[object]]] = {
    Capability.QR_PAYMENT: (Operation.CREATE_CHARGE, [make_request(method=ChargeMethod.QR)]),
    Capability.POS_PAYMENT: (Operation.CREATE_CHARGE, [make_request(method=ChargeMethod.POS)]),
    Capability.PAYMENT_STATUS: (Operation.GET_CHARGE, [None]),
    Capability.CANCEL_CHARGE: (Operation.CANCEL_CHARGE, [None, None]),
    Capability.REFUND: (Operation.REFUND, [None, None, None]),
    Capability.WEBHOOKS: (Operation.PARSE_WEBHOOK, [None]),
    Capability.POS_MANAGEMENT: (Operation.LIST_STORES, []),
}


@pytest.mark.parametrize("missing", list(Capability))
def test_AC_ENG_16_fake_missing_each_capability_never_invokes_hook(missing: Capability) -> None:
    """It declares the other six, so only the missing one can be the reason."""
    adapter = fake_adapter_class(capabilities=frozenset(Capability) - {missing})(make_context())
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
        "supported_currencies": frozenset({"USD"}),
        "charge_expiration": DurationRange(timedelta(minutes=1), timedelta(minutes=2)),
        "list_limit": 3,
        "webhook_max_age": timedelta(minutes=1),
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
