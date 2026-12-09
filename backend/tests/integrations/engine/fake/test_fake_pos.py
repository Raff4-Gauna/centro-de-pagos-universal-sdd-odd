"""The Stores and POS of the fake provider (SPEC-03 design §3.9 and §4.4)."""

from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from time import sleep
from typing import Any

import pytest

from apps.integrations import engine
from apps.integrations.engine import ErrorReason, FieldSpec, FieldType, Operation, ProviderRef
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import Body, ChargeOutcome, OperationRecord, world
from tests.fakes.engine import registry_override
from tests.integrations.engine.fake.helpers import fake, timeout

ENSURES = [Operation.ENSURE_STORE, Operation.ENSURE_POS]


def store(key: str = "k1", name: str = "A") -> ProviderRef:
    return fake().ensure_store(engine.EnsureStore(key, name, {"location": "Centro"}))


def pos(store_ref: ProviderRef, key: str = "p1", name: str = "Caja 1") -> ProviderRef:
    return fake().ensure_pos(engine.EnsurePos(key, store_ref, name))


def ensure(operation: Operation, store_ref: ProviderRef) -> ProviderRef:
    """A new Store, or a new POS in ``store_ref``."""
    return store("k9", "New") if operation is Operation.ENSURE_STORE else pos(store_ref, "p9")


def contents() -> tuple[object, object]:
    return fake().list_stores(), fake().list_pos()


def test_AC_ENG_09_fake_branch_link_read_through_registry() -> None:
    with registry_override(FakeAdapter):
        declared = engine.get_registry().get("fake")
    assert engine.Capability.POS_MANAGEMENT in declared.capabilities
    assert declared.list_limit == 500
    location = FieldSpec("location", FieldType.STRING, "Ubicación", required=True, secret=False)
    assert declared.field_schema.branch_link == (location,)


def test_AC_ENG_12_list_stores_returns_refs_and_names_without_effects() -> None:
    assert fake().list_stores() == ()
    first, second = store("k1", "A"), store("k2", "B")
    expected = (engine.ProviderStore(first, "A"), engine.ProviderStore(second, "B"))
    world.operations.clear()
    assert fake().list_stores() == fake().list_stores() == expected
    assert world.operations == [OperationRecord(operation=Operation.LIST_STORES)] * 2
    assert not Operation.LIST_STORES.mutating
    world.reset()
    assert fake().list_stores() == ()


def test_AC_ENG_13_ensure_store_reuses_existing_unchanged() -> None:
    ref = store("k1", "A")
    # Nothing is written, so there is nothing to change nor to lose.
    world.script(Operation.ENSURE_STORE, ChargeOutcome(changes={"name": "C"}, lost=timeout()))
    assert store("k1", "B") == ref
    assert [(each.operation, each.provider_ref, each.created) for each in world.operations] == [
        (Operation.ENSURE_STORE, ref, True),
        (Operation.ENSURE_STORE, ref, False),
    ]
    assert fake().list_stores() == (engine.ProviderStore(ref, "A"),)


def test_RN_ENG_12_ensure_pos_reuses_existing_unchanged() -> None:
    s1 = store()
    ref = pos(s1, name="Caja 1")
    assert pos(s1, name="Caja 2") == ref
    assert [each.created for each in world.operations] == [True, True, False]
    assert fake().list_pos() == (engine.ProviderPos(ref, "Caja 1", s1),)


def test_AC_ENG_14_ensure_pos_of_other_store_is_mismatch_without_mutation() -> None:
    s1, s2 = store("k1"), store("k2")
    ref = pos(s1)
    before = contents()
    with pytest.raises(engine.ProviderValidationError) as caught:
        pos(s2)
    assert caught.value.reason is ErrorReason.POS_STORE_MISMATCH
    failed = OperationRecord(operation=Operation.ENSURE_POS, provider_ref=ref, created=False)
    assert world.operations[-1] == failed
    assert contents() == before


@pytest.mark.parametrize("operation", ENSURES)
@pytest.mark.parametrize(
    "error",
    [
        engine.ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT),
        engine.ProviderUnknown(provider_code="fake", reason=ErrorReason.EXISTENCE_AMBIGUOUS),
    ],
)
def test_AC_ENG_14_existence_check_failure_creates_nothing(
    operation: Operation, error: engine.IntegrationError
) -> None:
    s1 = store()
    before = contents()
    world.script(operation, error)
    with pytest.raises(type(error)) as caught:
        ensure(operation, s1)
    assert caught.value is error
    assert world.operations[-1] == OperationRecord(operation=operation)
    assert contents() == before


@pytest.mark.parametrize("operation", ENSURES)
def test_RN_ENG_12_retry_after_a_lost_answer_finds_what_was_created(operation: Operation) -> None:
    s1 = store()
    world.script(operation, ChargeOutcome(lost=timeout()))
    with pytest.raises(engine.ProviderUnknown):
        ensure(operation, s1)
    made = world.operations[-1]
    assert made.created
    assert ensure(operation, s1) == made.provider_ref
    assert not world.operations[-1].created


def test_RF_ENG_05_ensure_pos_in_a_missing_store_creates_nothing() -> None:
    """Also if the Store is of another account: neither sees what the other has."""
    s1 = store()
    ref = pos(s1)
    other = fake(token="fake-valid-2")  # noqa: S106
    assert (other.list_stores(), other.list_pos()) == ((), ())
    with pytest.raises(engine.ProviderNotFound):
        other.ensure_pos(engine.EnsurePos("p1", s1, "Caja 1"))
    assert other.list_pos() == ()
    assert other.ensure_store(engine.EnsureStore("k1", "A", {})) != s1
    assert fake().list_pos() == (engine.ProviderPos(ref, "Caja 1", s1),)


def test_AC_ENG_30_list_pos_filters_by_store() -> None:
    s1, s2 = store("k1"), store("k2")
    first, second = pos(s1, "p1"), pos(s2, "p2")
    world.script(Operation.ENSURE_POS, ChargeOutcome(changes={"store": ""}))
    loose = pos(s1, "p3")
    assert len({first, second, loose}) == 3
    assert [each.ref for each in fake().list_pos(s1)] == [first]
    assert [each.ref for each in fake().list_pos(s2)] == [second]
    assert fake().list_pos(ProviderRef("fake-store-none")) == ()
    stores = [(each.ref, each.store_ref) for each in fake().list_pos()]
    assert stores == [(first, s1), (second, s2), (loose, None)]


def test_AC_ENG_30_fake_over_limit_is_too_many_resources() -> None:
    limited = fake(fake_adapter_class(list_limit=2))
    s1, s2 = store("k1"), store("k2")
    for ref, key in ((s1, "p1"), (s1, "p2"), (s2, "p3")):
        pos(ref, key)
    assert (
        len(limited.list_stores()) == len(limited.list_pos(s1)) == 2
    )  # the limit, after filtering
    store("k3")
    for too_many in (limited.list_stores, limited.list_pos):
        with pytest.raises(engine.ProviderValidationError) as caught:
            too_many()
        assert caught.value.reason is ErrorReason.TOO_MANY_RESOURCES


def test_RN_ENG_12_two_threads_with_the_same_key_make_one_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Slow(dict[str, Body]):
        def get(self, key: str, default: Any = None) -> Any:
            found = super().get(key, default)
            sleep(0.1)  # enough for the other thread to look for the key too
            return found

    monkeypatch.setattr(world.pos, "_stores", defaultdict(Slow))
    with ThreadPoolExecutor(2) as pool:
        refs = set(pool.map(lambda _: store(), range(2)))
    assert len(refs) == len(fake().list_stores()) == 1
    assert sorted(each.created for each in world.operations[:2]) == [False, True]


@pytest.mark.parametrize("operation", [Operation.LIST_STORES, Operation.LIST_POS])
def test_RF_ENG_05_a_list_can_only_be_scripted_to_fail(operation: Operation) -> None:
    with pytest.raises(TypeError, match="can't have a ChargeOutcome"):
        world.script(operation, ChargeOutcome())
    world.script(operation, engine.ProviderUnavailable(provider_code="fake"))
    with pytest.raises(engine.ProviderUnavailable):
        getattr(fake(), operation)()
    assert world.operations == [OperationRecord(operation=operation)]
