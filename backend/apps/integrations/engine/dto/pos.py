"""Store and POS DTOs of ``POS_MANAGEMENT`` (SPEC-03, design.md §3.5; RF-ENG-03, RN-ENG-12)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from apps.integrations.engine.dto.refs import ProviderRef
from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.values import require_text

_EXTERNAL_KEY = r"[A-Za-z0-9_-]+"


def _require_ref(value: object, name: str) -> None:
    if not isinstance(value, ProviderRef):
        raise ContractValueError(f"{name}: must be a ProviderRef")


@dataclass(frozen=True, slots=True)
class ProviderStore:
    """Store as the provider lists it."""

    ref: ProviderRef
    name: str

    def __post_init__(self) -> None:
        _require_ref(self.ref, "ref")
        require_text(self.name, 255, field="name")


@dataclass(frozen=True, slots=True)
class ProviderPos:
    """POS as the provider lists it; ``store_ref`` may be ``None`` (Q-316)."""

    ref: ProviderRef
    name: str
    store_ref: ProviderRef | None

    def __post_init__(self) -> None:
        _require_ref(self.ref, "ref")
        require_text(self.name, 255, field="name")
        if self.store_ref is not None:
            _require_ref(self.store_ref, "store_ref")


@dataclass(frozen=True, slots=True)
class EnsureStore:
    """Input of ``ensure_store`` (RN-ENG-12); ``data``: read-only copy, out of ``repr`` (C-10)."""

    external_key: str
    name: str
    data: Mapping[str, object] = field(repr=False)

    def __post_init__(self) -> None:
        require_text(self.external_key, 64, _EXTERNAL_KEY, field="external_key")
        require_text(self.name, 255, field="name")
        if not isinstance(self.data, Mapping):
            raise ContractValueError("data: must be a mapping")
        object.__setattr__(self, "data", MappingProxyType(dict(self.data)))


@dataclass(frozen=True, slots=True)
class EnsurePos:
    """Input of ``ensure_pos``: a POS of another Store is an error (RN-ENG-12)."""

    external_key: str
    store_ref: ProviderRef
    name: str

    def __post_init__(self) -> None:
        require_text(self.external_key, 64, _EXTERNAL_KEY, field="external_key")
        _require_ref(self.store_ref, "store_ref")
        require_text(self.name, 255, field="name")
