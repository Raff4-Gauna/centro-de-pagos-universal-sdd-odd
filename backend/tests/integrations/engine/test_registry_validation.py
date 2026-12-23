"""What ``ProviderRegistry.register`` demands from an adapter class (SPEC-03 design §3.8)."""

from __future__ import annotations

from abc import abstractmethod
from datetime import timedelta
from types import MappingProxyType
from typing import Any

import pytest

from apps.integrations.engine import (
    HOOKS_BY_CAPABILITY,
    MAX_OPERATION_TIME,
    BaseAdapter,
    Capability,
    EngineConfigurationError,
    FieldSchema,
    FieldSpec,
    FieldType,
    HttpTimeouts,
    Operation,
    ProviderEnvironment,
    ProviderRegistry,
)
from tests.integrations.engine.stubs import ChargeStub, StubAdapter

ALL = frozenset(Capability)
CHARGE = frozenset({Capability.QR_PAYMENT, Capability.PAYMENT_STATUS})
BRANCH_LINK = FieldSchema(branch_link=(FieldSpec("city", FieldType.STRING, "Ciudad", True),))


def declare(base: type[BaseAdapter] = ChargeStub, /, **attributes: object) -> type[BaseAdapter]:
    return type("Declared", (base,), attributes)


def accepted(adapter_cls: type[BaseAdapter]) -> bool:
    registry = ProviderRegistry()
    registry.register(adapter_cls)
    return registry.get("stub") is adapter_cls


def problem(adapter_cls: type[BaseAdapter]) -> str:
    """What the error says after the name of the class and its code; nothing gets registered."""
    registry = ProviderRegistry()
    with pytest.raises(EngineConfigurationError) as caught:
        registry.register(adapter_cls)
    assert registry.codes() == frozenset()
    name, _, text = str(caught.value).partition(" (stub): ")
    assert name == f"{adapter_cls.__module__}.{adapter_cls.__qualname__}"
    return text


def test_AC_ENG_15_complete_declarations_are_accepted() -> None:
    for adapter_cls in (StubAdapter, ChargeStub):
        assert accepted(adapter_cls)
    assert accepted(declare(field_schema=BRANCH_LINK))
    # Nothing to charge with nor webhooks: their declarations are optional.
    rest = ALL - CHARGE - {Capability.POS_PAYMENT, Capability.WEBHOOKS}
    assert accepted(declare(StubAdapter, capabilities=rest))


@pytest.mark.parametrize("capability", [Capability.QR_PAYMENT, Capability.POS_PAYMENT])
def test_AC_ENG_15_charge_capability_without_payment_status_rejected_naming_class(
    capability: Capability,
) -> None:
    alone = declare(capabilities=frozenset({capability}))
    assert problem(alone) == "a charge capability requires payment_status"
    assert accepted(declare(capabilities=frozenset({capability, Capability.PAYMENT_STATUS})))


@pytest.mark.parametrize(
    "missing", [{"supported_currencies": frozenset()}, {"charge_expiration": None}]
)
def test_RN_ENG_14_charge_capability_without_currencies_or_expiration_rejected(
    missing: dict[str, object],
) -> None:
    expected = "a charge capability requires supported_currencies and charge_expiration"
    assert problem(declare(capabilities=CHARGE, **missing)) == expected


def test_RN_ENG_09_webhooks_without_max_age_rejected() -> None:
    assert problem(declare(webhook_max_age=None)) == "webhooks requires webhook_max_age"
    assert accepted(declare(webhook_max_age=timedelta(seconds=1)))


def test_RF_ENG_06_branch_link_without_pos_management_rejected() -> None:
    without = ALL - {Capability.POS_MANAGEMENT}
    expected = "field_schema.branch_link requires pos_management"
    assert problem(declare(capabilities=without, field_schema=BRANCH_LINK)) == expected


@pytest.mark.parametrize("bad", [None, set(ALL), ("refund",), frozenset({"refund"})])
def test_RN_ENG_02_capabilities_must_be_frozenset_of_capability(bad: object) -> None:
    assert problem(declare(capabilities=bad)) == "capabilities must be a frozenset of Capability"


@pytest.mark.parametrize(
    ("attribute", "bad"),
    [
        ("display_name", [None, "", " ", 1]),
        ("environments", [None, frozenset(), {ProviderEnvironment.TEST}, frozenset({"test"})]),
        ("field_schema", [None, {}]),
        ("supported_currencies", [None, {"ARS"}, frozenset({"ars"}), frozenset({1})]),
        ("charge_expiration", [timedelta(minutes=5), (1, 2)]),
        ("webhook_max_age", [300, timedelta(0), timedelta(seconds=-1)]),
    ],
)
def test_RN_ENG_02_bad_class_attributes_rejected(attribute: str, bad: list[object]) -> None:
    for value in bad:
        assert problem(declare(**{attribute: value})).startswith(f"{attribute} must be a")


def test_RN_ENG_02_missing_class_attributes_rejected() -> None:
    bare = type("Bare", (BaseAdapter,), {"provider_code": "stub"})
    assert problem(bare) == "display_name must be a non-empty str"


def test_RNF_ENG_01_bad_http_timeouts_or_list_limit_rejected() -> None:
    for timeouts in (5, {"connect": 5}):
        expected = "http_timeouts must be an HttpTimeouts or None"
        assert problem(declare(http_timeouts=timeouts)) == expected
    for limit in (None, 0, -1, 10_001, True, 500.0, "500"):
        assert problem(declare(list_limit=limit)) == "list_limit must be an int from 1 to 10000"
    for limit in (1, 10_000):
        assert accepted(declare(list_limit=limit))


def test_AC_ENG_36_registry_rejects_adapter_with_operation_over_max() -> None:
    """The declaration can't be built, so the adapter never reaches the registry (design §3.5)."""
    phases = dict.fromkeys(("connect", "read", "write", "pool"), timedelta(seconds=1))
    registry = ProviderRegistry()

    def register(**operation: object) -> None:
        registry.register(declare(http_timeouts=HttpTimeouts(**phases, **operation)))  # type: ignore[arg-type]

    over = MAX_OPERATION_TIME + timedelta(seconds=1)
    for operation in (over, timedelta(0), timedelta(seconds=-1), None):
        with pytest.raises(EngineConfigurationError, match=r"^http_timeouts\.operation: "):
            register(operation=operation)
    with pytest.raises(TypeError):  # absent: the field is required
        register()
    assert registry.codes() == frozenset()
    assert accepted(declare(http_timeouts=HttpTimeouts(**phases, operation=MAX_OPERATION_TIME)))


@pytest.mark.parametrize(
    ("capability", "hook"),
    [(None, "_test_connection")]
    + [(capability, hook) for capability, hooks in HOOKS_BY_CAPABILITY.items() for hook in hooks],
)
def test_RN_ENG_13_missing_hook_of_declared_capability_rejected(
    capability: Capability | None, hook: str
) -> None:
    def empty(self: Any, *args: object) -> None: ...

    for missing in (getattr(BaseAdapter, hook), None, abstractmethod(empty)):
        assert problem(declare(**{hook: missing})) == f"{hook} is not implemented"
    if capability is not None:  # without the capabilities that use it, the hook is not needed
        users = {each for each, hooks in HOOKS_BY_CAPABILITY.items() if hook in hooks}
        if Capability.PAYMENT_STATUS in users:
            users |= {Capability.QR_PAYMENT, Capability.POS_PAYMENT}
        unused = {hook: getattr(BaseAdapter, hook), "capabilities": ALL - users}
        assert accepted(declare(**unused))


@pytest.mark.parametrize("operation", list(Operation))
def test_RN_ENG_02_template_replaced_behind_the_guard_rejected(
    operation: Operation,
) -> None:
    def unchecked(self: Any, *args: object) -> None: ...

    class Unguarded(ChargeStub):
        def __init_subclass__(cls) -> None:
            """Without ``super()``: the check of ``BaseAdapter`` doesn't run in the subclasses."""

    late = declare()
    setattr(late, operation.value, unchecked)
    middle = declare(Unguarded, **{operation.value: unchecked})
    for bad in (late, middle, declare(middle)):
        assert problem(bad) == f"{operation.value} is a template method of the engine"


def _step(section: object, values: object) -> dict[str, object]:
    return {}


@pytest.mark.parametrize(
    ("version", "steps"),
    [
        (1, MappingProxyType({})),
        (2, MappingProxyType({1: _step})),
        (3, MappingProxyType({1: _step, 2: _step})),
        (3, {2: _step, 1: _step}),
    ],
)
def test_AC_ENG_37_registry_accepts_complete_chain(version: int, steps: object) -> None:
    assert accepted(declare(field_schema=FieldSchema(version=version), field_migrations=steps))


@pytest.mark.parametrize(
    ("version", "steps"),
    [
        (3, {1: _step}),
        (3, {2: _step}),
        (3, {1: _step, 2: _step, 3: _step}),
        (3, {0: _step, 1: _step, 2: _step}),
        (3, {1: _step, 2: "fake-step-leak-7f3a"}),
        (2, {1: None}),
        (1, {1: _step}),
        (3, [_step, _step]),
        (3, None),
        (2, {True: _step}),
        (2, {"1": _step}),
    ],
    ids=[
        "missing_last",
        "missing_first",
        "extra_key",
        "zero_key",
        "not_callable",
        "none_step",
        "steps_on_version_one",
        "not_mapping",
        "none",
        "bool_key",
        "str_key",
    ],
)
def test_AC_ENG_37_registry_rejects_incomplete_chain(version: int, steps: object) -> None:
    adapter_cls = declare(field_schema=FieldSchema(version=version), field_migrations=steps)
    text = problem(adapter_cls)  # names the class (checked by ``problem``)
    assert text == "field_migrations must have one step for each version from 1 to N-1"
    assert "fake-step-leak" not in text
    assert "_step" not in text
