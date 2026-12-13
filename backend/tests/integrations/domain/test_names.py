"""Names (``domain/names.py``): RN-INT-01, RN-INT-23, Q-426, Q-437 a), AC-INT-28. No database."""

from __future__ import annotations

import unicodedata

import pytest

from apps.integrations.domain.names import name_key, normalize_name, provider_name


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
    with pytest.raises(TypeError):
        provider_name(value)  # type: ignore[arg-type]


def test_RN_INT_23_provider_name_drops_only_what_the_engine_rejects() -> None:
    """Q-437 a): the categories Cc, Cf, Zl and Zp, over every assigned character of Unicode."""
    categories = {chr(code): unicodedata.category(chr(code)) for code in range(0x110000)}
    dropped = "".join(c for c, each in categories.items() if each in {"Cc", "Cf", "Zl", "Zp"})
    others = {"Cc", "Cf", "Zl", "Zp", "Cn", "Co", "Cs"}
    kept = "".join(c for c, each in categories.items() if each not in others)
    assert provider_name(f"a{dropped}b") == "ab"
    assert provider_name(f"a{kept}b") == f"a{kept}b"


@pytest.mark.parametrize(
    ("raw", "sent"),
    [
        ("Centro", "Centro"),
        ("  Centro  Norte ", "Centro  Norte"),
        ("\u200b Centro \u200b", "Centro"),  # trimmed after the cleaning
        ("Ñandú 🍕", "Ñandú 🍕"),
        ("\u200b\u2060 ", ""),
    ],
)
def test_RN_INT_23_provider_name_is_trimmed_after_cleaning(raw: str, sent: str) -> None:
    assert provider_name(raw) == sent
