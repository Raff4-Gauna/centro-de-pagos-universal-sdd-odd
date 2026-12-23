"""Steps that carry stored field data to the current schema version (design §3.6, ADR-0015).

An adapter that changes its schema raises ``FieldSchema.version`` and declares, in
``field_migrations``, the step from each previous version to the next. A step is pure: no network,
no Django, no log, never a secret. The engine applies the chain; when to apply it and what is valid
afterwards is SPEC-04 (RN-INT-28).
Pure Python: no Django, no network.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from apps.integrations.engine.errors import ContractValueError
from apps.integrations.engine.fields import FieldSection, _valid_name

if TYPE_CHECKING:
    from apps.integrations.engine.adapter import BaseAdapter

# As SPEC-04 stores it in jsonb; a decimal goes as its text (C-02).
StoredValue = str | int | bool | None
FieldMigration = Callable[[FieldSection, Mapping[str, StoredValue]], Mapping[str, StoredValue]]

MigrationFailure = Literal["step_failed", "invalid_result", "newer_than_adapter"]

_STORABLE = (str, int, bool, type(None))


class FieldMigrationError(Exception):
    """Stored data that can't reach the current version. Never carries values (C-06).

    Outside the ``IntegrationError`` taxonomy: no provider was called.
    """

    def __init__(
        self,
        section: FieldSection,
        from_version: int,
        to_version: int,
        kind: MigrationFailure,
    ) -> None:
        self.section = section
        self.from_version = from_version
        self.to_version = to_version
        self.kind = kind
        super().__init__(
            f"FieldMigrationError section={section.value} from={from_version} "
            f"to={to_version} kind={kind}"
        )

    def __repr__(self) -> str:
        return str(self)


def migrate_fields(
    adapter_cls: type[BaseAdapter],
    section: FieldSection,
    values: Mapping[str, StoredValue],
    *,
    from_version: int,
) -> dict[str, StoredValue]:
    """``values`` of ``section``, stored in ``from_version``, carried to the adapter's version.

    Each step gets a read-only copy. The result is not checked against the current schema.
    """
    if not isinstance(section, FieldSection):
        raise ContractValueError("section: must be a FieldSection")
    if type(from_version) is not int or from_version < 1:
        raise ContractValueError("from_version: must be an int >= 1")
    version = adapter_cls.field_schema.version
    if from_version > version:
        raise FieldMigrationError(section, from_version, version, "newer_than_adapter")
    current = dict(values)
    for number in range(from_version, version):
        current = _apply(adapter_cls.field_migrations[number], section, current, number)
    return current


def _apply(
    step: FieldMigration, section: FieldSection, values: dict[str, StoredValue], number: int
) -> dict[str, StoredValue]:
    result: object = None
    failed = False
    try:
        result = step(section, MappingProxyType(dict(values)))
    except Exception:
        # Its message may carry values: the error is raised after the block, so that neither
        # ``__cause__`` nor ``__context__`` keeps it (C-06; ``from None`` would keep the context).
        failed = True
    if failed:
        raise FieldMigrationError(section, number, number + 1, "step_failed")
    copy = _storable_copy(result)
    if copy is None:
        raise FieldMigrationError(section, number, number + 1, "invalid_result")
    return copy


def _storable_copy(result: object) -> dict[str, StoredValue] | None:
    """A copy if ``result`` maps valid field names to ``StoredValue`` (a ``float`` or ``Decimal``
    is not one), otherwise ``None``. A mapping that fails while being read is not one either."""
    if not isinstance(result, Mapping):
        return None
    try:
        copy = dict(result.items())
    except Exception:
        return None
    if all(_valid_name(name) and type(value) in _STORABLE for name, value in copy.items()):
        return copy
    return None
