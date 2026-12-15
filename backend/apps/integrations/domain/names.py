"""Names of integrations and cash registers (RN-INT-01, Q-426, Q-413 a)). Pure: no Django.

``normalize_name`` is what the services store: the spaces at both ends removed, the case kept for
display. ``name_key`` is what two names are compared by: the normalized name in lower case, as the
``Lower(name)`` of the unique constraints (``integration_unique_active_name``,
``cash_register_unique_active_name``) compares them, so a service and the database agree on what
collides (" cuenta 1 " and "Cuenta 1" do). Python's ``str.lower`` and PostgreSQL's ``lower`` may
differ on a handful of letters; the constraint has the final word (ADR-0002 §2).

``provider_name`` is the name of a ``Branch`` or a register as ``ensure_store``/``ensure_pos`` get
it (RN-INT-12, RN-INT-23, Q-437 a)). Only what is sent changes: never the stored name nor the
stable keys. Which characters go is the engine's own rule, asked to ``require_text``.
"""

from __future__ import annotations

from apps.integrations.engine import ContractValueError, require_text


def normalize_name(name: str) -> str:
    """``name`` without spaces at both ends; an empty result is the caller's ``required``."""
    if not isinstance(name, str):
        raise TypeError("a name is text")
    return name.strip()


def name_key(name: str) -> str:
    """The form two names are compared by: normalized and in lower case."""
    return normalize_name(name).lower()


def provider_name(name: str) -> str:
    """``name`` without the characters the engine rejects, trimmed; it may be left empty."""
    return normalize_name("".join(char for char in normalize_name(name) if _is_sendable(char)))


def _is_sendable(char: str) -> bool:
    try:
        require_text(char, 1)
    except ContractValueError:
        return False
    return True
