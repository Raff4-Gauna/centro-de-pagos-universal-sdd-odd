"""``ProviderRegistry`` and the registry of the process (SPEC-03 design §3.8)."""

from __future__ import annotations

from typing import Any

import pytest

from apps.integrations.engine import (
    BaseAdapter,
    EngineConfigurationError,
    ProviderNotRegistered,
    ProviderRegistry,
    get_registry,
)
from tests.fakes.engine import registry_override
from tests.integrations.engine.stubs import StubAdapter


class OtherAdapter(StubAdapter):
    provider_code = "other"


class SameCode(StubAdapter):
    """Inherits the code of ``StubAdapter``."""


def with_code(code: object) -> type[BaseAdapter]:
    return type("Coded", (StubAdapter,), {"provider_code": code})


def rejected(registry: ProviderRegistry, adapter_cls: Any) -> str:
    """The message of the rejection, which leaves the registry as it was."""
    codes = registry.codes()
    with pytest.raises(EngineConfigurationError) as caught:
        registry.register(adapter_cls)
    assert registry.codes() == codes
    return str(caught.value)


def test_AC_ENG_01_get_returns_registered_class() -> None:
    registry = ProviderRegistry()
    registry.register(StubAdapter)
    registry.register(OtherAdapter)
    assert registry.get("stub") is StubAdapter
    assert registry.get("other") is OtherAdapter


@pytest.mark.parametrize("second", [SameCode, StubAdapter])
def test_AC_ENG_01_duplicate_code_rejected(second: type[BaseAdapter]) -> None:
    registry = ProviderRegistry()
    registry.register(StubAdapter)
    message = rejected(registry, second)
    first = "tests.integrations.engine.stubs.StubAdapter"
    assert message == (
        f"{second.__module__}.{second.__qualname__}: "
        f"provider_code 'stub' already registered by {first}"
    )
    assert registry.get("stub") is StubAdapter


@pytest.mark.parametrize("code", ["nope", "STUB", "stub ", ""])
def test_AC_ENG_29_get_unknown_raises_provider_not_registered(code: str) -> None:
    registry = ProviderRegistry()
    registry.register(StubAdapter)
    with pytest.raises(ProviderNotRegistered) as caught:
        registry.get(code)
    assert caught.value.provider_code == code


def test_AC_ENG_29_codes_returns_exactly_registered() -> None:
    registry = ProviderRegistry()
    empty = registry.codes()
    registry.register(StubAdapter)
    registry.register(OtherAdapter)
    assert registry.codes() == frozenset({"stub", "other"})
    assert empty == frozenset()
    assert ProviderRegistry().codes() == frozenset()  # nothing shared between registries


@pytest.mark.parametrize(
    "code",
    [
        None,
        1,
        "",
        "a",
        "a" * 33,
        "Stub",
        "mercadoPago",
        "1stub",
        "_stub",
        "mercado-pago",
        "stub\n",
        "ñandu",
    ],
)
def test_RN_ENG_01_invalid_code_rejected(code: object) -> None:
    message = rejected(ProviderRegistry(), with_code(code))
    assert message == f"{__name__}.Coded: invalid provider_code {code!r}"


@pytest.mark.parametrize("code", ["ab", "a" * 32, "mercado_pago2"])
def test_RN_ENG_01_valid_code_accepted(code: str) -> None:
    registry = ProviderRegistry()
    registry.register(with_code(code))
    assert registry.codes() == {code}


def test_RN_ENG_01_non_adapter_class_rejected() -> None:
    class Lookalike:
        provider_code = "lookalike"

    for bad in (Lookalike, Lookalike(), None, "apps.x.Adapter"):
        assert rejected(ProviderRegistry(), bad).endswith(": must be a subclass of BaseAdapter")
    message = rejected(ProviderRegistry(), BaseAdapter)
    assert message.endswith(".BaseAdapter: invalid provider_code None")


def test_RF_ENG_01_registry_override_swaps_the_registry_of_the_process() -> None:
    before = get_registry()
    codes = before.codes()
    with registry_override(StubAdapter) as registry:
        assert get_registry() is registry
        assert registry.codes() == {"stub"}
        with registry_override(OtherAdapter):
            assert get_registry().codes() == {"other"}
        assert get_registry() is registry
    assert get_registry() is before
    with pytest.raises(RuntimeError, match="test failed"), registry_override(StubAdapter):
        raise RuntimeError("test failed")
    with pytest.raises(EngineConfigurationError), registry_override(StubAdapter, SameCode):
        pytest.fail("entered with a bad list")
    assert get_registry() is before
    assert before.codes() == codes
