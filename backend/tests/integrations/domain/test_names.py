"""Names (``domain/names.py``): RN-INT-01, Q-426, AC-INT-28 (the normalization). No database."""

from __future__ import annotations

import pytest

from apps.integrations.domain.names import name_key, normalize_name


@pytest.mark.parametrize(
    ("raw", "stored", "key"),
    [
        ("Cuenta 1", "Cuenta 1", "cuenta 1"),
        ("  cuenta 1 ", "cuenta 1", "cuenta 1"),
        ("\tCUENTA 1\n", "CUENTA 1", "cuenta 1"),
        ("Cuenta  1", "Cuenta  1", "cuenta  1"),  # only the ends: inner spaces stay
        ("Caja Ñandú", "Caja Ñandú", "caja ñandú"),
        ("   ", "", ""),
    ],
)
def test_AC_INT_28_normalize_trims_and_lowercases(raw: str, stored: str, key: str) -> None:
    """The stored name is trimmed and keeps its case; two names compare in lower case (Q-426)."""
    assert normalize_name(raw) == stored
    assert name_key(raw) == key
    # "Cuenta 1" and "  cuenta 1 " collide, as the Lower(name) of the unique constraint has it.
    assert name_key(raw) == name_key(stored)


def test_AC_INT_28_names_that_collide_and_names_that_do_not() -> None:
    assert name_key("Cuenta 1") == name_key("  cuenta 1 ") == name_key("CUENTA 1")
    assert name_key("Cuenta 1") != name_key("Cuenta 2")
    assert name_key("Cuenta 1") != name_key("Cuenta  1")


@pytest.mark.parametrize("value", [None, 1, b"Cuenta 1"])
def test_RN_INT_01_a_name_is_text(value: object) -> None:
    with pytest.raises(TypeError):
        normalize_name(value)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        name_key(value)  # type: ignore[arg-type]
