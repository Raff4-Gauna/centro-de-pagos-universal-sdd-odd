"""Reference to a provider resource (SPEC-03, design.md §3.5; RN-ENG-12)."""

from __future__ import annotations

from dataclasses import dataclass

from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.values import require_text


@dataclass(frozen=True, slots=True)
class ProviderRef:
    """1…128 printable characters without spaces: fits the ``varchar(128)`` refs of SPEC-04."""

    value: str

    def __post_init__(self) -> None:
        require_text(self.value, 128, r"\S+", field="provider_ref")
        if not self.value.isprintable():
            raise ContractValueError("provider_ref: invalid text")

    def __str__(self) -> str:
        return self.value
