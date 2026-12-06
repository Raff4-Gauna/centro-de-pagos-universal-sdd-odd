"""Field declarations an adapter asks the core to collect (SPEC-03, design.md §3.6; RF-ENG-06).

A ``FieldSpec`` declared wrong is an adapter declared wrong: it raises ``EngineConfigurationError``
with a fixed message that names the field and the attribute, never a value (RN-ENG-08, C-06).
Cross-field invariants (unique names, ``secret`` only in ``credentials``) belong to ``FieldSchema``.
Pure Python: no Django, no network.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Literal, NoReturn

from apps.integrations.engine.errors import ContractValueError, EngineConfigurationError
from apps.integrations.engine.values import require_text

_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_LABEL_MAX = 80
_HELP_TEXT_MAX = 300
_MAX_LENGTH_RANGE = range(1, 2049)
_DECIMAL_PLACES_RANGE = range(0, 7)


class FieldType(StrEnum):
    STRING = "string"
    INTEGER = "integer"
    BOOLEAN = "boolean"
    CHOICE = "choice"
    DECIMAL = "decimal"


class FieldSection(StrEnum):
    CREDENTIALS = "credentials"
    CONFIGURATION = "configuration"
    BRANCH_LINK = "branch_link"


def _is_int(value: object) -> bool:
    """``True`` for a real ``int``; ``bool`` is not a valid integer here."""
    return type(value) is int


def _valid_name(value: object) -> bool:
    return isinstance(value, str) and _NAME.fullmatch(value) is not None


@dataclass(frozen=True, slots=True)
class FieldSpec:
    """One declared field: name, type, required, secret, format validation and help (AC-ENG-09)."""

    name: str
    type: FieldType
    label: str
    required: bool = True
    secret: bool = False
    help_text: str = ""
    pattern: str | None = None
    max_length: int | None = None
    choices: tuple[str, ...] = ()
    min_value: int | Decimal | None = None
    max_value: int | Decimal | None = None
    decimal_places: int | None = None

    def __post_init__(self) -> None:
        if not _valid_name(self.name):
            raise EngineConfigurationError("field_spec.name: must match ^[a-z][a-z0-9_]{0,63}$")
        if not isinstance(self.type, FieldType):
            self._fail("type", "must be a FieldType")
        self._check_texts()
        for flag in ("required", "secret"):
            if type(getattr(self, flag)) is not bool:
                self._fail(flag, "must be a bool")
        self._check_string_attributes()
        self._check_choices()
        self._check_bounds()

    def _fail(self, attribute: str, reason: str) -> NoReturn:
        raise EngineConfigurationError(f"field_spec[{self.name}].{attribute}: {reason}")

    def _check_texts(self) -> None:
        # require_text applies Q-328's control-character rule; its error is a declaration error.
        try:
            require_text(self.label, _LABEL_MAX, field="label")
        except ContractValueError:
            self._fail("label", "must be 1-80 characters without control characters")
        if self.help_text != "":
            try:
                require_text(self.help_text, _HELP_TEXT_MAX, field="help_text")
            except ContractValueError:
                self._fail("help_text", "must be up to 300 characters without control characters")

    def _check_string_attributes(self) -> None:
        is_string = self.type is FieldType.STRING
        if self.secret and not is_string:
            self._fail("secret", "only allowed on string fields")
        if self.pattern is not None:
            if not is_string:
                self._fail("pattern", "only allowed on string fields")
            if not isinstance(self.pattern, str):
                self._fail("pattern", "must be a str")
            try:
                re.compile(self.pattern)
            except re.error:
                self._fail("pattern", "does not compile")
        if self.max_length is not None:
            if not is_string:
                self._fail("max_length", "only allowed on string fields")
            if not _is_int(self.max_length) or self.max_length not in _MAX_LENGTH_RANGE:
                self._fail("max_length", "must be an int in 1-2048")

    def _check_choices(self) -> None:
        if not isinstance(self.choices, tuple):
            self._fail("choices", "must be a tuple of str")
        if self.type is not FieldType.CHOICE:
            if self.choices:
                self._fail("choices", "only allowed on choice fields")
            return
        if not self.choices:
            self._fail("choices", "required on choice fields")
        if not all(isinstance(choice, str) and choice for choice in self.choices):
            self._fail("choices", "must be non-empty str values")
        if len(set(self.choices)) != len(self.choices):
            self._fail("choices", "must not repeat")

    def _check_bounds(self) -> None:
        if self.type is FieldType.DECIMAL:
            places = self.decimal_places
            if not _is_int(places) or places not in _DECIMAL_PLACES_RANGE:
                self._fail("decimal_places", "required on decimal fields, an int in 0-6")
        elif self.decimal_places is not None:
            self._fail("decimal_places", "only allowed on decimal fields")

        for attribute in ("min_value", "max_value"):
            value = getattr(self, attribute)
            if value is None:
                continue
            if self.type is FieldType.INTEGER:
                if not _is_int(value):
                    self._fail(attribute, "must be an int on integer fields")
            elif self.type is FieldType.DECIMAL:
                # Never float (C-02). A bound with more places than decimal_places is unreachable.
                if (
                    type(value) is not Decimal
                    or not value.is_finite()
                    or -int(value.as_tuple().exponent) > (self.decimal_places or 0)
                ):
                    self._fail(attribute, "must be a finite Decimal within decimal_places")
            else:
                self._fail(attribute, "only allowed on integer and decimal fields")

        if (
            self.min_value is not None
            and self.max_value is not None
            and self.min_value > self.max_value
        ):
            self._fail("min_value", "must be <= max_value")


@dataclass(frozen=True, slots=True)
class FieldIssue:
    """A field ``validate_fields`` rejects; it never carries the value (design §3.6, RN-ENG-08)."""

    section: FieldSection
    name: str
    code: Literal["invalid"] = "invalid"

    def __post_init__(self) -> None:
        if not isinstance(self.section, FieldSection):
            raise ContractValueError("field_issue.section: must be a FieldSection")
        if not _valid_name(self.name):
            raise ContractValueError("field_issue.name: must match ^[a-z][a-z0-9_]{0,63}$")
        if self.code != "invalid":
            raise ContractValueError("field_issue.code: must be 'invalid'")
