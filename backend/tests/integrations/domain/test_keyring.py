"""The keyring (``apps/integrations/keyring.py``): ADR-0003 §4, RNF-INT-02, RN-INT-04.

Synthetic keys only, built here from fixed bytes: no key appears as text in the repo (C-06).
"""

from __future__ import annotations

import base64
import copy
import pickle

import pytest

from apps.integrations.keyring import KEY_BYTES, Keyring, KeyringError, parse_keyring

K1 = bytes(range(KEY_BYTES))
K2 = bytes(range(100, 100 + KEY_BYTES))


def b64(raw: bytes, *, padded: bool = False) -> str:
    text = base64.urlsafe_b64encode(raw).decode("ascii")
    return text if padded else text.rstrip("=")


def test_RNF_INT_02_parse_reads_pairs_and_active_id() -> None:
    keyring = parse_keyring(
        f" k1:{b64(K1)} , 2026-rotation:{b64(K2, padded=True)} ", "2026-rotation"
    )

    assert keyring.active_id == "2026-rotation"
    assert keyring.ids == ("2026-rotation", "k1")
    assert keyring.active_key() == K2
    assert keyring.get("k1") == K1
    assert keyring.get("k3") is None


@pytest.mark.parametrize(
    ("raw", "active", "message"),
    [
        ("", "k1", "no keys"),
        ("   ", "k1", "no keys"),
        (f"k1:{b64(K1)}", "k2", "'k2' is not in the keyring"),
        (f"k1:{b64(K1)}", "", "active id must match"),
        (f"k1:{b64(K1)}", "K1", "active id must match"),
        (f"k1:{b64(K1)},k1:{b64(K2)}", "k1", "'k1': the id is repeated"),
        (f"K1:{b64(K1)}", "k1", "entry 1: the id must match"),
        (f"key_1:{b64(K1)}", "k1", "entry 1: the id must match"),
        (f"{'k' * 33}:{b64(K1)}", "k1", "entry 1: the id must match"),
        (b64(K1), "k1", "entry 1: it is not id:key"),
        (f"k1:{b64(K1)},k2:", "k1", "entry 2: it is not id:key"),
        (f"k1:{b64(K1)},,k2:{b64(K2)}", "k1", "entry 2: it is not id:key"),
        (f"k1:{b64(K1[:16])}", "k1", "'k1': it must decode to exactly 32 bytes"),
        (f"k1:{b64(K1 + b'x')}", "k1", "'k1': it must decode to exactly 32 bytes"),
        (f"k1:{b64(K1).replace('A', '+')}+/", "k1", "'k1': it is not base64url"),
        (f"k1:{b64(K1)[:-1]}!", "k1", "'k1': it is not base64url"),
        ("k1:a", "k1", "'k1': it is not base64url"),
    ],
)
def test_RNF_INT_02_keyring_parse_errors(raw: str, active: str, message: str) -> None:
    with pytest.raises(KeyringError) as raised:
        parse_keyring(raw, active)

    assert message in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__context__ is None
    # A bad entry may be a key: the message never echoes key material.
    for secret in (b64(K1), b64(K2), b64(K1)[:20], b64(K2)[:20]):
        assert secret not in str(raised.value)


@pytest.mark.parametrize(
    ("active", "keys", "message"),
    [
        ("k1", {}, "no keys"),
        ("k1", {"k1": K1[:31]}, "'k1': it must be exactly 32 bytes"),
        ("k1", {"k1": "x" * 32}, "'k1': it must be exactly 32 bytes"),
        ("k1", {"k1": K1, "bad id": K2}, "key 2: the id must match"),
        ("k2", {"k1": K1}, "'k2' is not in the keyring"),
    ],
)
def test_RNF_INT_02_keyring_construction_errors(
    active: str, keys: dict[str, object], message: str
) -> None:
    with pytest.raises(KeyringError) as raised:
        Keyring(active, keys)  # type: ignore[arg-type]

    assert message in str(raised.value)


def test_RNF_INT_02_keyring_is_immutable() -> None:
    source = {"k1": K1}
    keyring = Keyring("k1", source)
    source["k1"] = K2  # the caller's mapping is copied

    assert keyring.active_key() == K1
    with pytest.raises(AttributeError):
        keyring.active_id = "k2"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        keyring._keys = {}
    with pytest.raises(TypeError):
        keyring._keys["k1"] = K2  # type: ignore[index]


def test_RN_INT_04_keyring_repr_has_no_bytes_and_never_pickles() -> None:
    keyring = parse_keyring(f"k1:{b64(K1)},k2:{b64(K2)}", "k2")

    for text in (repr(keyring), str(keyring), f"{keyring}", f"{keyring!r}"):
        assert text == "Keyring(active='k2', ids=['k1', 'k2'])"
    with pytest.raises(TypeError):
        pickle.dumps(keyring)
    with pytest.raises(TypeError):
        copy.copy(keyring)
