"""The credential envelope (``domain/credential_cipher.py``): ADR-0003 §1-§3, RNF-INT-02.

Pure: no database. Synthetic keys and values only (``fake-secret-…``, C-06). The envelope test
rebuilds a blob with ``AESGCM`` and the literal AAD of ADR-0003 §3, so a change of layout fails here
and not silently on the rows already stored.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import replace

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from apps.integrations.domain.credential_cipher import (
    MAX_PLAINTEXT_BYTES,
    CredentialCipherError,
    CredentialDecryptError,
    CredentialKeyUnavailable,
    Sealed,
    aad,
    open_sealed,
    seal,
)
from apps.integrations.keyring import Keyring

K1 = bytes(range(32))
K2 = bytes(range(100, 132))
ORG_A, ORG_B = uuid.UUID(int=0xA), uuid.UUID(int=0xB)
INTEGRATION_A, INTEGRATION_B = uuid.UUID(int=0xA1), uuid.UUID(int=0xB1)
SECRETS = {"access_token": "fake-secret-access-1", "webhook_secret": "fake-secret-webhook-1"}


def assert_no_chain(error: BaseException) -> None:
    """Nothing chained: a JSONDecodeError keeps the plaintext, a UnicodeDecodeError its bytes."""
    assert error.__cause__ is None
    assert error.__context__ is None


ONLY_K1 = Keyring("k1", {"k1": K1})
K2_ACTIVE = Keyring("k2", {"k1": K1, "k2": K2})
ONLY_K2 = Keyring("k2", {"k2": K2})
K1_ACTIVE_BOTH = Keyring("k1", {"k1": K1, "k2": K2})


def test_RNF_INT_02_roundtrip() -> None:
    sealed = seal(ONLY_K1, ORG_A, INTEGRATION_A, SECRETS)

    assert (sealed.key_id, sealed.format_version) == ("k1", 1)
    assert open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, sealed) == SECRETS
    for value in SECRETS.values():
        assert value.encode() not in sealed.blob
    # Non-ASCII values survive the canonical JSON; an empty set is a valid set.
    unicode = {"clave": "fake-secret-ñandú-€"}
    assert (
        open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, seal(ONLY_K1, ORG_A, INTEGRATION_A, unicode))
        == unicode
    )
    assert open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, seal(ONLY_K1, ORG_A, INTEGRATION_A, {})) == {}


def test_RNF_INT_02_envelope_layout_matches_adr(monkeypatch: pytest.MonkeyPatch) -> None:
    nonce = bytes(range(12))
    monkeypatch.setattr("os.urandom", lambda size: nonce[:size])
    binding = (
        b"cpu:integration-credentials:v1|00000000-0000-0000-0000-00000000000a"
        b"|00000000-0000-0000-0000-0000000000a1|k1"
    )
    canonical = b'{"access_token":"fake-secret-access-1","webhook_secret":"fake-secret-webhook-1"}'

    sealed = seal(ONLY_K1, ORG_A, INTEGRATION_A, dict(reversed(SECRETS.items())))

    assert aad(ORG_A, INTEGRATION_A, "k1") == binding
    assert sealed.blob == nonce + AESGCM(K1).encrypt(nonce, canonical, binding)
    assert len(sealed.blob) == 12 + len(canonical) + 16


def test_RNF_INT_02_nonce_differs_per_seal() -> None:
    blobs = [seal(ONLY_K1, ORG_A, INTEGRATION_A, SECRETS).blob for _ in range(50)]

    assert len({blob[:12] for blob in blobs}) == 50
    assert len(set(blobs)) == 50


@pytest.mark.parametrize(
    ("organization", "integration", "key_id"),
    [
        (ORG_B, INTEGRATION_A, "k1"),
        (ORG_A, INTEGRATION_B, "k1"),
        (ORG_B, INTEGRATION_B, "k1"),
        (ORG_A, INTEGRATION_A, "k2"),  # relabeled with another key of the keyring
    ],
    ids=["other-org", "other-integration", "other-both", "other-key-id"],
)
def test_RNF_INT_02_other_org_integration_or_key_id_fails(
    organization: uuid.UUID, integration: uuid.UUID, key_id: str
) -> None:
    sealed = seal(K1_ACTIVE_BOTH, ORG_A, INTEGRATION_A, SECRETS)

    with pytest.raises(CredentialDecryptError) as raised:
        open_sealed(K2_ACTIVE, organization, integration, replace(sealed, key_id=key_id))

    assert str(raised.value) == "the credential set could not be decrypted"
    assert_no_chain(raised.value)


@pytest.mark.parametrize(
    "tamper",
    [
        lambda blob: bytes([blob[0] ^ 1]) + blob[1:],  # nonce
        lambda blob: blob[:12] + bytes([blob[12] ^ 1]) + blob[13:],  # ciphertext
        lambda blob: blob[:-1] + bytes([blob[-1] ^ 1]),  # tag
        lambda blob: blob[:-1],  # truncated
        lambda blob: blob[:27],  # shorter than nonce + tag
        lambda blob: b"",
    ],
    ids=["nonce", "ciphertext", "tag", "truncated", "too-short", "empty"],
)
def test_RNF_INT_02_tampered_blob_fails(tamper: object) -> None:
    sealed = seal(ONLY_K1, ORG_A, INTEGRATION_A, SECRETS)
    tampered = replace(sealed, blob=tamper(sealed.blob))  # type: ignore[operator]

    with pytest.raises(CredentialDecryptError) as raised:
        open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, tampered)
    assert_no_chain(raised.value)


def test_RNF_INT_02_unknown_format_or_not_a_set_fails() -> None:
    sealed = seal(ONLY_K1, ORG_A, INTEGRATION_A, SECRETS)
    with pytest.raises(CredentialDecryptError) as raised:
        open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, replace(sealed, format_version=2))
    assert_no_chain(raised.value)

    # A well-authenticated plaintext that is not a mapping of text to text is still refused.
    plaintexts = (b"[1]", b'{"a":1}', b"null", b"\xff\xfe", b'{"k":"fake-secret-x"', b"not json")
    for plaintext in plaintexts:
        nonce = bytes(12)
        blob = nonce + AESGCM(K1).encrypt(nonce, plaintext, aad(ORG_A, INTEGRATION_A, "k1"))
        with pytest.raises(CredentialDecryptError) as raised:
            open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, Sealed(key_id="k1", blob=blob))
        assert_no_chain(raised.value)


def test_RNF_INT_02_unknown_key_id_raises_unavailable() -> None:
    sealed = seal(ONLY_K1, ORG_A, INTEGRATION_A, SECRETS)

    with pytest.raises(CredentialKeyUnavailable) as raised:
        open_sealed(ONLY_K2, ORG_A, INTEGRATION_A, sealed)
    assert_no_chain(raised.value)

    assert raised.value.key_id == "k1"
    assert isinstance(raised.value, CredentialCipherError)
    assert not isinstance(raised.value, CredentialDecryptError)


def test_RNF_INT_02_plaintext_limit() -> None:
    overhead = len(json.dumps({"k": ""}, separators=(",", ":")))
    exact = {"k": "x" * (MAX_PLAINTEXT_BYTES - overhead)}
    sealed = seal(ONLY_K1, ORG_A, INTEGRATION_A, exact)
    assert open_sealed(ONLY_K1, ORG_A, INTEGRATION_A, sealed) == exact

    with pytest.raises(ValueError, match="exceed 16384 bytes") as raised:
        seal(ONLY_K1, ORG_A, INTEGRATION_A, {"k": "x" * (MAX_PLAINTEXT_BYTES - overhead + 1)})
    assert "xxx" not in str(raised.value)
    # Multibyte characters count as bytes, not characters.
    with pytest.raises(ValueError, match="exceed"):
        seal(ONLY_K1, ORG_A, INTEGRATION_A, {"k": "€" * (MAX_PLAINTEXT_BYTES // 3)})


@pytest.mark.parametrize(
    "secrets",
    [{"k": 1}, {1: "v"}, [("k", "v")], "fake-secret-text"],
    ids=["int-value", "int-name", "list", "text"],
)
def test_RNF_INT_02_seal_needs_text_fields(secrets: object) -> None:
    with pytest.raises(TypeError) as raised:
        seal(ONLY_K1, ORG_A, INTEGRATION_A, secrets)  # type: ignore[arg-type]

    assert "fake-secret" not in str(raised.value)


def test_RNF_INT_02_aad_needs_uuids() -> None:
    with pytest.raises(TypeError):
        aad(str(ORG_A), INTEGRATION_A, "k1")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        seal(ONLY_K1, ORG_A, str(INTEGRATION_A), SECRETS)  # type: ignore[arg-type]


def test_AC_INT_44_reads_with_row_key_and_seals_with_active() -> None:
    """K2 joins as active: K1 rows of A and B still open, a new seal uses K2; K1 can then go."""
    old_a = seal(ONLY_K1, ORG_A, INTEGRATION_A, SECRETS)
    old_b = seal(ONLY_K1, ORG_B, INTEGRATION_B, {"access_token": "fake-secret-access-b"})

    assert open_sealed(K2_ACTIVE, ORG_A, INTEGRATION_A, old_a) == SECRETS
    assert open_sealed(K2_ACTIVE, ORG_B, INTEGRATION_B, old_b) == {
        "access_token": "fake-secret-access-b"
    }
    replaced = seal(K2_ACTIVE, ORG_A, INTEGRATION_A, {"access_token": "fake-secret-access-2"})
    assert replaced.key_id == "k2"

    # Re-encrypting is open with the row's key and seal with the active one: same content.
    reencrypted = seal(
        K2_ACTIVE, ORG_B, INTEGRATION_B, open_sealed(K2_ACTIVE, ORG_B, INTEGRATION_B, old_b)
    )
    assert reencrypted.key_id == "k2"
    assert reencrypted.blob[:12] != old_b.blob[:12]

    # Without K1 the new rows still open; a row left on K1 says which key it lacks.
    assert open_sealed(ONLY_K2, ORG_A, INTEGRATION_A, replaced) == {
        "access_token": "fake-secret-access-2"
    }
    assert open_sealed(ONLY_K2, ORG_B, INTEGRATION_B, reencrypted)["access_token"].endswith("-b")
    with pytest.raises(CredentialKeyUnavailable):
        open_sealed(ONLY_K2, ORG_A, INTEGRATION_A, old_a)


def test_RN_INT_04_keyring_and_sealed_repr_have_no_bytes(caplog: pytest.LogCaptureFixture) -> None:
    sealed = seal(K2_ACTIVE, ORG_A, INTEGRATION_A, SECRETS)
    caplog.set_level(logging.DEBUG)
    logging.getLogger("tests.integrations").info("sealed %r with %r", sealed, K2_ACTIVE)
    assert "Sealed(key_id='k2', format_version=1) with Keyring(" in caplog.text

    texts = [repr(sealed), str(sealed), f"{sealed}", repr(K2_ACTIVE), str(K2_ACTIVE), caplog.text]
    assert repr(sealed) == "Sealed(key_id='k2', format_version=1)"
    assert repr(K2_ACTIVE) == "Keyring(active='k2', ids=['k1', 'k2'])"
    for text in texts:
        for forbidden in (sealed.blob.hex(), repr(sealed.blob), K1.hex(), K2.hex(), repr(K2)):
            assert forbidden not in text
        for value in SECRETS.values():
            assert value not in text
    for error in (CredentialDecryptError(), CredentialKeyUnavailable("k1")):
        assert "fake-secret" not in str(error)
