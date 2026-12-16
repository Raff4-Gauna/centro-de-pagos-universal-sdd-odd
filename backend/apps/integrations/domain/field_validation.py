"""Values of one section checked against the adapter's schema (RN-INT-07, design.md §7, AC-INT-05).

Pure: no Django, no database, no network. The schema is the engine's ``FieldSpec`` (SPEC-03
design.md §3.6); this module only reads it. ``validate_section(specs, values)`` is the field by
field check every create and edit runs before ``validate_fields`` of the adapter and before
``test_connection``:

- the section is an object of at most 32 keys and 16 KiB (``too_large`` on the section);
- a key the schema does not declare is ``unknown_field``; a key that cannot be a field name
  (``^[a-z][a-z0-9_]{0,63}$``) is not echoed: it is one ``unknown_field`` on the section;
- a required field that is absent, ``None`` or ``""`` is ``required``; an optional one is left out;
- a text PostgreSQL's ``jsonb`` cannot keep is ``invalid`` (``is_storable``: U+0000 or a lone
  surrogate, which is not valid UTF-8). Any other character is accepted;
- the type, ``max_length`` (never more than 2048), ``pattern`` (``fullmatch``, after the length cut,
  so the adapter's expression never runs on a long text), ``choices``, ``min_value``/``max_value``
  and ``decimal_places`` give ``invalid``.

A ``decimal`` is read as ``Decimal`` from a plain decimal text (``"12.50"``), an ``int`` or a
``Decimal``, never from a ``float`` (C-02). Its decimals are the written ones: ``"1.50"`` has two.

Messages are fixed per code: an error names the field by ``name`` and never carries a value, not
even of a non-secret field (design.md §7, one rule for both). ``ValidatedSection`` keeps the clean
values out of its ``repr``: a credentials section holds secrets in clear text (C-06).
``sections_too_large`` is the 16 KiB of credentials + configuration + data together.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from types import MappingProxyType

from apps.integrations.engine import FieldSpec, FieldType

MAX_TEXT_LENGTH = 2048
MAX_SECTION_FIELDS = 32
MAX_SECTION_BYTES = 16 * 1024

_FIELD_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_DECIMAL_TEXT = re.compile(r"-?[0-9]+(\.[0-9]+)?")

CleanValue = str | int | bool | Decimal


class FieldErrorCode(StrEnum):
    """The per-field codes of ``validation_error`` this check gives (design.md §6.2)."""

    REQUIRED = "required"
    INVALID = "invalid"
    UNKNOWN_FIELD = "unknown_field"
    TOO_LARGE = "too_large"


FIELD_MESSAGES: Mapping[FieldErrorCode, str] = MappingProxyType(
    {
        FieldErrorCode.REQUIRED: "Este campo es obligatorio.",
        FieldErrorCode.INVALID: "El valor de este campo no es válido.",
        FieldErrorCode.UNKNOWN_FIELD: "Este campo no se acepta.",
        FieldErrorCode.TOO_LARGE: "Los datos superan el tamaño permitido.",
    }
)


@dataclass(frozen=True, slots=True)
class FieldError:
    """One rejected field; ``name`` is ``None`` when the error is about the whole section."""

    name: str | None
    code: FieldErrorCode

    @property
    def message(self) -> str:
        return FIELD_MESSAGES[self.code]

    def __str__(self) -> str:
        return f"{self.name or '<section>'}: {self.code.value}"


@dataclass(frozen=True, slots=True)
class ValidatedSection:
    """The clean values (declared fields only) and the errors, in declared order."""

    values: Mapping[str, CleanValue] = field(repr=False)
    errors: tuple[FieldError, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def payload_size(values: Mapping[object, object]) -> int:
    """Bytes of ``values`` as compact UTF-8 JSON; what is not JSON counts by its text."""
    text = json.dumps(
        {str(key): value for key, value in values.items()},
        ensure_ascii=False,
        separators=(",", ":"),
        default=str,
    )
    # A lone surrogate is counted, not raised: its field is refused later as ``invalid``.
    return len(text.encode("utf-8", "surrogatepass"))


def is_storable(text: str) -> bool:
    """Whether PostgreSQL can keep ``text``: valid UTF-8 without U+0000."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\x00" not in text


def sections_too_large(*sections: Mapping[object, object]) -> bool:
    """``True`` if the sections of one body add up to more than 16 KiB (design.md §7)."""
    return sum(payload_size(section) for section in sections) > MAX_SECTION_BYTES


def validate_section(specs: Sequence[FieldSpec], values: object) -> ValidatedSection:
    """Check ``values`` against ``specs``; nothing here logs or raises with a value (RN-INT-07)."""
    if not isinstance(values, Mapping):
        return _rejected(FieldErrorCode.INVALID)
    if len(values) > MAX_SECTION_FIELDS or payload_size(values) > MAX_SECTION_BYTES:
        return _rejected(FieldErrorCode.TOO_LARGE)

    errors: list[FieldError] = []
    clean: dict[str, CleanValue] = {}
    for spec in specs:
        raw = values.get(spec.name)
        if raw is None or raw == "":
            if spec.required:
                errors.append(FieldError(spec.name, FieldErrorCode.REQUIRED))
            continue
        value = _clean(spec, raw)
        if value is None:
            errors.append(FieldError(spec.name, FieldErrorCode.INVALID))
        else:
            clean[spec.name] = value

    errors.extend(_unknown_keys(specs, values))
    return ValidatedSection(values=clean, errors=tuple(errors))


def _rejected(code: FieldErrorCode) -> ValidatedSection:
    return ValidatedSection(values={}, errors=(FieldError(None, code),))


def _unknown_keys(specs: Sequence[FieldSpec], values: Mapping[object, object]) -> list[FieldError]:
    declared = {spec.name for spec in specs}
    unknown = [key for key in values if key not in declared]
    named = sorted(key for key in unknown if isinstance(key, str) and _FIELD_NAME.fullmatch(key))
    errors = [FieldError(key, FieldErrorCode.UNKNOWN_FIELD) for key in named]
    if len(named) < len(unknown):
        errors.append(FieldError(None, FieldErrorCode.UNKNOWN_FIELD))
    return errors


def _clean(spec: FieldSpec, raw: object) -> CleanValue | None:
    """The value ``spec`` accepts, or ``None`` if it is ``invalid``."""
    match spec.type:
        case FieldType.STRING:
            return _clean_string(spec, raw)
        case FieldType.CHOICE:
            return raw if isinstance(raw, str) and raw in spec.choices else None
        case FieldType.BOOLEAN:
            return raw if type(raw) is bool else None
        case FieldType.INTEGER:
            if type(raw) is not int or not _within(spec, raw):
                return None
            return raw
        case FieldType.DECIMAL:
            return _clean_decimal(spec, raw)
    return None


def _clean_string(spec: FieldSpec, raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    # The length is cut first: the adapter's pattern only runs on a bounded text.
    if len(raw) > min(spec.max_length or MAX_TEXT_LENGTH, MAX_TEXT_LENGTH):
        return None
    if not is_storable(raw):
        return None
    if spec.pattern is not None and re.fullmatch(spec.pattern, raw) is None:
        return None
    return raw


def _clean_decimal(spec: FieldSpec, raw: object) -> Decimal | None:
    if type(raw) is int:
        value = Decimal(raw)
    elif type(raw) is Decimal:
        value = raw
    elif isinstance(raw, str):
        if len(raw) > MAX_TEXT_LENGTH or _DECIMAL_TEXT.fullmatch(raw) is None:
            return None
        try:
            value = Decimal(raw)
        except InvalidOperation:  # pragma: no cover - the expression above only lets digits by
            return None
    else:
        return None  # a float included: it is never read (C-02)
    if not value.is_finite():
        return None
    exponent = value.as_tuple().exponent
    places = -exponent if isinstance(exponent, int) and exponent < 0 else 0
    if places > (spec.decimal_places or 0) or not _within(spec, value):
        return None
    return value


def _within(spec: FieldSpec, value: int | Decimal) -> bool:
    if spec.min_value is not None and value < spec.min_value:
        return False
    return spec.max_value is None or value <= spec.max_value
