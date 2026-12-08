"""Templates of ``POS_MANAGEMENT``: the provider's Stores and POS (SPEC-03 design §3.4, RN-ENG-12).

A mixin that ``BaseAdapter`` inherits; an adapter implements the hooks at the end.
Pure Python: no Django, no network.
"""

from __future__ import annotations

from typing import final

from apps.integrations.engine.adapter_core import (
    AdapterCore,
    require_capability,
    require_ref,
    run_hook,
)
from apps.integrations.engine.capabilities import Operation
from apps.integrations.engine.dto import (
    EnsurePos,
    EnsureStore,
    ProviderPos,
    ProviderRef,
    ProviderStore,
)
from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.operations import require_list, require_result, require_same


class PosTemplates(AdapterCore):
    """``list_*`` return the whole list, up to ``list_limit``; the adapter pages inside (Q-316)."""

    @final
    def list_stores(self) -> tuple[ProviderStore, ...]:
        """The Stores of the account, without effects."""
        operation = Operation.LIST_STORES
        cls = type(self)
        require_capability(cls, operation)

        def hook() -> tuple[ProviderStore, ...]:
            stores = self._list_stores()
            return require_list(operation, stores, ProviderStore, cls.list_limit, cls.provider_code)

        return run_hook(self, operation, hook)

    @final
    def list_pos(self, store_ref: ProviderRef | None = None) -> tuple[ProviderPos, ...]:
        """The POS of the account, or only those of ``store_ref``, without effects."""
        operation = Operation.LIST_POS
        cls = type(self)
        require_capability(cls, operation)
        if store_ref is not None:
            require_ref(store_ref, field="store_ref")

        def hook() -> tuple[ProviderPos, ...]:
            listed = self._list_pos(store_ref)
            found = require_list(operation, listed, ProviderPos, cls.list_limit, cls.provider_code)
            if store_ref is not None:
                for pos in found:
                    require_same(operation, "store_ref", pos.store_ref, store_ref)
            return found

        return run_hook(self, operation, hook)

    @final
    def ensure_store(self, request: EnsureStore) -> ProviderRef:
        """The Store with that ``external_key``: the existing one, unchanged, or a new one."""
        operation = Operation.ENSURE_STORE
        require_capability(type(self), operation)
        if not isinstance(request, EnsureStore):
            raise ContractValueError("request: must be an EnsureStore")

        def hook() -> ProviderRef:
            return require_result(operation, self._ensure_store(request), ProviderRef)

        return run_hook(self, operation, hook)

    @final
    def ensure_pos(self, request: EnsurePos) -> ProviderRef:
        """Like ``ensure_store``; an existing POS of another Store is an error of the hook."""
        operation = Operation.ENSURE_POS
        require_capability(type(self), operation)
        if not isinstance(request, EnsurePos):
            raise ContractValueError("request: must be an EnsurePos")

        def hook() -> ProviderRef:
            return require_result(operation, self._ensure_pos(request), ProviderRef)

        return run_hook(self, operation, hook)

    # Hooks. ``_list_*`` may stop paging at ``list_limit + 1`` elements, never before: a list cut at
    # the limit looks complete. ``_ensure_*`` look for the ``external_key`` first and never create
    # blindly: an ambiguous answer is ``ProviderUnknown(existence_ambiguous)``, and a POS of another
    # Store, ``ProviderValidationError(pos_store_mismatch)`` (design §4.4).

    def _list_stores(self) -> tuple[ProviderStore, ...]:
        raise NotImplementedError

    def _list_pos(self, store_ref: ProviderRef | None) -> tuple[ProviderPos, ...]:
        raise NotImplementedError

    def _ensure_store(self, request: EnsureStore) -> ProviderRef:
        raise NotImplementedError

    def _ensure_pos(self, request: EnsurePos) -> ProviderRef:
        raise NotImplementedError
