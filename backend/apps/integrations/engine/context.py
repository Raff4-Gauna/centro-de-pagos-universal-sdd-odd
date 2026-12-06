"""What an adapter receives: ``IntegrationContext`` and ``Credentials`` (SPEC-03, design §3.12, §7).

04 resolves the context for one integration (``for_tenant``); the adapter never reaches the
core's database nor keeps the account on its own (RN-ENG-03, Q-315). ``Credentials`` never leaves
the process: it is not a ``Mapping`` (log redaction turns it into ``<Credentials>``), its text is
constant and pickle, copy and JSON fail, so it can't reach a Celery argument nor Redis
(RN-ENG-08, ADR-0003 §7, C-06).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import NoReturn
from uuid import UUID

from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.values import require_text

_NOT_SERIALIZABLE = "Credentials can't be serialized nor copied (RN-ENG-08)"


class ProviderEnvironment(StrEnum):
    """Provider environment; same values as 04's ``IntegrationEnvironment`` (RN-ENG-03)."""

    TEST = "test"
    PRODUCTION = "production"


class Credentials:
    """The resolved credential fields of one integration, by name; never in text nor serialized."""

    __slots__ = ("_values",)
    _values: dict[str, str]

    def __init__(self, values: Mapping[str, str]) -> None:
        if not isinstance(values, Mapping) or not all(
            isinstance(name, str) and isinstance(value, str) for name, value in values.items()
        ):
            raise TypeError("Credentials: names and values must be str")
        if hasattr(self, "_values"):
            raise AttributeError("Credentials is read-only")
        object.__setattr__(self, "_values", dict(values))

    def get(self, name: str) -> str:
        """The value of field ``name``; an unknown name raises ``KeyError`` with the name only."""
        try:
            return self._values[name]
        except KeyError:
            raise KeyError(name) from None

    def names(self) -> frozenset[str]:
        """The field names, without values."""
        return frozenset(self._values)

    def __repr__(self) -> str:
        return "<Credentials>"

    __str__ = __repr__

    def __setattr__(self, name: str, value: object) -> NoReturn:
        raise AttributeError("Credentials is read-only")

    def __delattr__(self, name: str) -> NoReturn:
        raise AttributeError("Credentials is read-only")

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        raise TypeError(_NOT_SERIALIZABLE)

    def __reduce__(self) -> NoReturn:
        raise TypeError(_NOT_SERIALIZABLE)

    def __getstate__(self) -> NoReturn:
        raise TypeError(_NOT_SERIALIZABLE)

    def __copy__(self) -> NoReturn:
        raise TypeError(_NOT_SERIALIZABLE)

    def __deepcopy__(self, memo: object) -> NoReturn:
        raise TypeError(_NOT_SERIALIZABLE)


@dataclass(frozen=True, slots=True, kw_only=True)
class IntegrationContext:
    """One integration as 04 resolved it; ``credentials`` and ``configuration`` out of ``repr``."""

    integration_id: UUID
    organization_id: UUID
    environment: ProviderEnvironment
    account_id: str | None
    credentials: Credentials = field(repr=False)
    configuration: Mapping[str, object] = field(repr=False)

    def __post_init__(self) -> None:
        for name in ("integration_id", "organization_id"):
            if not isinstance(getattr(self, name), UUID):
                raise ContractValueError(f"{name}: must be a UUID")
        if not isinstance(self.environment, ProviderEnvironment):
            raise ContractValueError("environment: must be a ProviderEnvironment")
        if self.account_id is not None:
            require_text(self.account_id, 128, r"\S+", field="account_id")
        if not isinstance(self.credentials, Credentials):
            raise ContractValueError("credentials: must be Credentials")
        if not isinstance(self.configuration, Mapping):
            raise ContractValueError("configuration: must be a mapping")
        object.__setattr__(self, "configuration", MappingProxyType(dict(self.configuration)))
