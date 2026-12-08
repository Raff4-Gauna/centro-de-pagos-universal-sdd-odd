"""Store and POS templates of ``BaseAdapter``: arguments and postconditions (SPEC-03 §3.4)."""

from __future__ import annotations

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import Capability, ErrorReason, Operation, ProviderRef
from tests.integrations.engine.stubs import ChargeStub, make_context, rejected_before_hook

S1, S2 = ProviderRef("store-1"), ProviderRef("store-2")
STORES = (engine.ProviderStore(S1, "Centro"), engine.ProviderStore(S2, "Norte"))
POS_1 = engine.ProviderPos(ProviderRef("pos-1"), "Caja 1", S1)
POS_2 = engine.ProviderPos(ProviderRef("pos-2"), "Caja 2", S2)
LOOSE = engine.ProviderPos(ProviderRef("pos-3"), "Caja 3", None)
NEW_STORE = engine.EnsureStore("branch_1", "Centro", {})
NEW_POS = engine.EnsurePos("register_1", S1, "Caja 1")


class Limited(ChargeStub):
    """At most two elements; the instance says more, which the engine must ignore."""

    list_limit = 2

    def __init__(self, context: engine.IntegrationContext, **outcomes: object) -> None:
        super().__init__(context, **outcomes)
        vars(self).update(list_limit=99, provider_code="x")


def play(operation: Operation, outcome: object, *args: object) -> object:
    """Run the template with a hook that gives ``outcome``; the hook got the same arguments."""
    adapter = Limited(make_context(), **{operation.value: outcome})
    try:
        return getattr(adapter, operation)(*args)
    finally:
        assert adapter.calls == [(operation, args)]


def test_AC_ENG_12_list_stores_without_pos_management_never_calls_hook() -> None:
    class NoPos(ChargeStub):
        capabilities = frozenset(Capability) - {Capability.POS_MANAGEMENT}

    adapter = NoPos(make_context(), list_stores=STORES)
    vars(adapter)["capabilities"] = frozenset(Capability)  # only the class counts
    error = rejected_before_hook(engine.CapabilityNotSupported, adapter, Operation.LIST_STORES)
    assert error.capability is Capability.POS_MANAGEMENT
    assert error.operation is Operation.LIST_STORES


@pytest.mark.parametrize(
    ("operation", "args", "outcome"),
    [
        (Operation.LIST_STORES, (), STORES),  # exactly the limit
        (Operation.LIST_STORES, (), ()),
        (Operation.LIST_POS, (None,), (POS_1, LOOSE)),
        (Operation.LIST_POS, (S1,), (POS_1,)),
        (Operation.LIST_POS, (S1,), ()),
        (Operation.ENSURE_STORE, (NEW_STORE,), S1),
        (Operation.ENSURE_POS, (NEW_POS,), POS_1.ref),
    ],
)
def test_RF_ENG_03_pos_templates_return_what_the_hook_returns(
    operation: Operation, args: tuple[object, ...], outcome: object
) -> None:
    with capture_logs() as logs:
        assert play(operation, outcome, *args) is outcome
    assert [(log["operation"], log["outcome"]) for log in logs] == [(operation.value, "ok")]


def test_AC_ENG_30_list_pos_without_store_ref_asks_for_all() -> None:
    adapter = ChargeStub(make_context(), list_pos=(POS_1, POS_2, LOOSE))
    assert adapter.list_pos() == (POS_1, POS_2, LOOSE)
    assert adapter.calls == [(Operation.LIST_POS, (None,))]


@pytest.mark.parametrize(
    ("operation", "args", "outcome"),
    [
        (Operation.LIST_STORES, (), (*STORES, STORES[0])),
        (Operation.LIST_POS, (None,), (POS_1, POS_2, LOOSE)),
        (Operation.LIST_POS, (S1,), (POS_1, POS_2, LOOSE)),  # before the Store is checked
    ],
)
def test_AC_ENG_30_list_over_limit_is_too_many_resources(
    operation: Operation, args: tuple[object, ...], outcome: object
) -> None:
    with capture_logs() as logs, pytest.raises(engine.ProviderValidationError) as caught:
        play(operation, outcome, *args)
    reason = ErrorReason.TOO_MANY_RESOURCES
    assert (caught.value.reason, caught.value.provider_code) == (reason, "stub")
    assert [(log["outcome"], log["reason"]) for log in logs] == [("error", reason.value)]


@pytest.mark.parametrize("other", [POS_2, LOOSE])
def test_AC_ENG_30_list_pos_with_store_ref_rejects_other_store(other: engine.ProviderPos) -> None:
    with capture_logs() as logs, pytest.raises(engine.AdapterContractError) as caught:
        play(Operation.LIST_POS, (POS_1, other), S1)
    assert str(caught.value) == "_list_pos: returned another store_ref"
    assert [log["outcome"] for log in logs] == ["error"]


@pytest.mark.parametrize("outcome", [None, list(STORES), (STORES[0], POS_1), iter(STORES)])
def test_RF_ENG_03_list_requires_a_tuple_of_its_dto(outcome: object) -> None:
    with pytest.raises(engine.AdapterContractError) as caught:
        play(Operation.LIST_STORES, outcome)
    assert str(caught.value) == "_list_stores: must return a tuple of ProviderStore"
    with pytest.raises(engine.AdapterContractError, match="must return a tuple of ProviderPos"):
        play(Operation.LIST_POS, STORES, None)


@pytest.mark.parametrize(
    ("operation", "field", "bad"),
    [
        (Operation.LIST_POS, "store_ref", "store-1"),
        (Operation.LIST_POS, "store_ref", ""),
        (Operation.ENSURE_STORE, "request", NEW_POS),
        (Operation.ENSURE_POS, "request", NEW_STORE),
    ],
)
def test_RF_ENG_03_bad_pos_arguments_rejected_before_hook(
    operation: Operation, field: str, bad: object
) -> None:
    adapter = ChargeStub(make_context())
    error = rejected_before_hook(engine.ContractValueError, adapter, operation, bad)
    assert str(error).startswith(f"{field}: ")


@pytest.mark.parametrize("outcome", [RuntimeError("token-1"), None, "store-1"])
@pytest.mark.parametrize(
    ("operation", "request_"),
    [(Operation.ENSURE_STORE, NEW_STORE), (Operation.ENSURE_POS, NEW_POS)],
)
def test_RN_ENG_12_foreign_exception_in_ensure_becomes_unknown(
    operation: Operation, request_: object, outcome: object
) -> None:
    """A result of another type too: nobody knows whether the resource was created."""
    with capture_logs() as logs, pytest.raises(engine.ProviderUnknown) as caught:
        play(operation, outcome, request_)
    assert caught.value.reason is ErrorReason.ADAPTER_ERROR
    assert [log.get("alert") for log in logs] == [None, True]
    assert "token-1" not in str(logs)


def test_RN_ENG_12_pos_of_another_store_propagates() -> None:
    reason = ErrorReason.POS_STORE_MISMATCH
    error = engine.ProviderValidationError(provider_code="stub", reason=reason)
    with pytest.raises(engine.ProviderValidationError) as caught:
        play(Operation.ENSURE_POS, error, NEW_POS)
    assert caught.value is error
