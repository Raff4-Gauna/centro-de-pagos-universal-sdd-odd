"""A stored section carried to the adapter's current schema (RN-INT-28, design.md §12.3, ADR-0015).

Pure: no Django, no database, no network, no log (the caller logs, design.md §12.4).

- ``current_section``: (1) the engine's ``migrate_fields``; (2) a name the current schema declares
  secret is refused (a value in clear text that would now be secret is neither shown nor used);
  (3) ``validate_section`` with the non-secret ``FieldSpec`` of the section; (4) in
  ``credentials``, every required secret of the current schema is in ``secret_names`` (the names
  of the sealed set: nothing is decrypted); (5) the values in storable form (a ``Decimal`` as its
  text, C-02). It also validates when the stored version is the current one: a schema changed
  without raising its version fails closed. ``validate_fields`` of the adapter does not run.
- ``declared_only``: what is stored, kept to the names the current schema declares non-secret,
  without validating; what the detail shows when ``current_section`` fails.

``FieldDataOutdated`` carries the section, the versions and the ``kind``, never a value nor a field
name (C-06). It is raised outside any ``except`` block, so neither ``__cause__`` nor
``__context__`` keeps the engine's error or the step's (``from None`` would keep the context).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Literal

from apps.integrations.domain.field_validation import validate_section
from apps.integrations.engine import (
    BaseAdapter,
    FieldMigrationError,
    FieldSection,
    FieldSpec,
    StoredValue,
    migrate_fields,
)

# The engine's ``kind`` of ``FieldMigrationError``, the same three (design.md §12.4).
OutdatedKind = Literal["step_failed", "invalid_result", "newer_than_adapter"]


class FieldDataOutdated(Exception):  # noqa: N818 - the name design.md §12.3 fixes
    """A stored section that can't be used in the current schema (Q-454 a), Q-455 a), Q-456 a)).

    ``from_version``/``to_version`` are the step's for ``step_failed`` and the stored and current
    versions otherwise.
    """

    def __init__(
        self,
        section: FieldSection,
        from_version: int,
        to_version: int,
        kind: OutdatedKind,
    ) -> None:
        self.section = section
        self.from_version = from_version
        self.to_version = to_version
        self.kind = kind
        super().__init__(
            f"FieldDataOutdated section={section.value} from={from_version} "
            f"to={to_version} kind={kind}"
        )

    def __repr__(self) -> str:
        return str(self)


def _specs(adapter_cls: type[BaseAdapter], section: FieldSection) -> tuple[FieldSpec, ...]:
    specs: tuple[FieldSpec, ...] = getattr(adapter_cls.field_schema, section.value)
    return specs


def current_section(
    adapter_cls: type[BaseAdapter],
    section: FieldSection,
    values: Mapping[str, StoredValue],
    *,
    stored_version: int,
    secret_names: frozenset[str] = frozenset(),
) -> dict[str, StoredValue]:
    """``values`` of ``section``, stored in ``stored_version``, in the current version and valid.

    ``secret_names`` are the secret fields of the stored set (only read in ``credentials``).
    Raises ``FieldDataOutdated``; never writes nor changes ``values``.
    """
    migrated = _migrated(adapter_cls, section, values, stored_version)
    if isinstance(migrated, FieldDataOutdated):
        raise migrated  # outside the ``except`` block: nothing chained

    specs = _specs(adapter_cls, section)
    checked = validate_section([spec for spec in specs if not spec.secret], migrated)
    if not checked.ok or not _secrets_ok(section, specs, migrated, secret_names):
        version = adapter_cls.field_schema.version
        raise FieldDataOutdated(section, stored_version, version, "invalid_result")
    return {
        name: str(value) if isinstance(value, Decimal) else value
        for name, value in checked.values.items()
    }


def _migrated(
    adapter_cls: type[BaseAdapter],
    section: FieldSection,
    values: Mapping[str, StoredValue],
    stored_version: int,
) -> dict[str, StoredValue] | FieldDataOutdated:
    """Step (1): the engine's result, or the error to raise, built in the ``except``."""
    try:
        return migrate_fields(adapter_cls, section, values, from_version=stored_version)
    except FieldMigrationError as error:
        failure = FieldDataOutdated(section, error.from_version, error.to_version, error.kind)
    return failure


def _secrets_ok(
    section: FieldSection,
    specs: tuple[FieldSpec, ...],
    migrated: Mapping[str, StoredValue],
    secret_names: frozenset[str],
) -> bool:
    """Steps (2) and (4): no value of a now secret field, and every required secret is sealed."""
    secrets = [spec for spec in specs if spec.secret]
    # Defense in depth, kept on purpose (a credentials check): today ``validate_section`` already
    # rejects a name it is not given as non-secret, so ``current_section`` never gets here with one.
    if any(spec.name in migrated for spec in secrets):
        return False  # pragma: no cover - unreachable while step (3) runs first
    if section is not FieldSection.CREDENTIALS:
        return True
    return all(spec.name in secret_names for spec in secrets if spec.required)


def declared_only(
    adapter_cls: type[BaseAdapter],
    section: FieldSection,
    values: Mapping[str, StoredValue],
) -> dict[str, StoredValue]:
    """``values`` kept to the fields the current schema declares non-secret, without validating."""
    declared = [spec.name for spec in _specs(adapter_cls, section) if not spec.secret]
    return {name: values[name] for name in declared if name in values}
