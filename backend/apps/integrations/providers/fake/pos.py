"""Stores and POS of the fake provider (SPEC-03 design §3.9 and §4.4, RN-ENG-12).

``FakeWorld`` owns the only ``PosDirectory`` and lends it its lock, its scripts and its record.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from threading import Lock
from typing import TYPE_CHECKING
from uuid import uuid4

from apps.integrations.engine import Operation, ProviderPos, ProviderRef, ProviderStore

if TYPE_CHECKING:
    from apps.integrations.providers.fake.world import Body, ChargeOutcome

# Account -> external key -> what the provider has.
type Resources = defaultdict[str, dict[str, Body]]


class NoStoreError(Exception):
    """The account has no Store with that id."""


class OtherStoreError(Exception):
    """The POS exists, but not in that Store."""


class PosDirectory:
    def __init__(
        self,
        lock: Lock,
        next_outcome: Callable[[Operation], ChargeOutcome],
        record: Callable[[Operation, ProviderRef | None, bool], None],
    ) -> None:
        self._lock = lock
        self._next_outcome = next_outcome
        self._record = record
        self._stores: Resources = defaultdict(dict)
        self._pos: Resources = defaultdict(dict)

    def list_stores(self, account: str) -> tuple[ProviderStore, ...]:
        stores = self._list(Operation.LIST_STORES, self._stores, account)
        return tuple(ProviderStore(ProviderRef(each["id"]), each["name"]) for each in stores)

    def list_pos(self, account: str, store_ref: ProviderRef | None) -> tuple[ProviderPos, ...]:
        """All of them, or only those of ``store_ref``: one without a Store is of none."""
        return tuple(
            ProviderPos(
                ProviderRef(each["id"]),
                each["name"],
                ProviderRef(each["store"]) if each["store"] else None,
            )
            for each in self._list(Operation.LIST_POS, self._pos, account)
            if store_ref is None or each["store"] == store_ref.value
        )

    def ensure_store(self, account: str, external_key: str, name: str) -> ProviderRef:
        new = {"id": f"fake-store-{uuid4().hex}", "name": name}
        return self._ensure(Operation.ENSURE_STORE, self._stores, account, external_key, new)

    def ensure_pos(
        self, account: str, external_key: str, store_ref: ProviderRef, name: str
    ) -> ProviderRef:
        new = {"id": f"fake-pos-{uuid4().hex}", "name": name, "store": store_ref.value}
        return self._ensure(Operation.ENSURE_POS, self._pos, account, external_key, new)

    def _list(self, operation: Operation, resources: Resources, account: str) -> list[Body]:
        with self._lock:
            self._record(operation, None, False)
            self._next_outcome(operation)  # only an error can be scripted
            return [dict(each) for each in resources[account].values()]

    def _ensure(
        self, operation: Operation, resources: Resources, account: str, key: str, new: Body
    ) -> ProviderRef:
        """The resource with that key, unchanged, or ``new`` if there is none."""
        found, created, store = None, False, new.get("store")  # a Store has no ``store``
        with self._lock:  # two threads with the same key make one
            try:
                # A scripted error is the query that fails: without its answer nothing is created.
                outcome = self._next_outcome(operation)
                found = resources[account].get(key)
                if found is None:
                    stores = {each["id"] for each in self._stores[account].values()}
                    if store is not None and store not in stores:
                        raise NoStoreError
                    found = resources[account][key] = {**new, **outcome.changes}
                    created = True
                    if outcome.lost is not None:
                        raise outcome.lost
                elif found.get("store") != store:
                    raise OtherStoreError
                return ProviderRef(found["id"])
            finally:
                ref = None if found is None else ProviderRef(found["id"])
                self._record(operation, ref, created)

    def reset(self) -> None:
        self._stores.clear()
        self._pos.clear()
