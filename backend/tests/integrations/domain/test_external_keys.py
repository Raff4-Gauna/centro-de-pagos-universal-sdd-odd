"""External keys (``domain/external_keys.py``): RN-INT-12, RN-INT-23, design.md §4.6. No database.

The expected values are computed here from the formula of design.md §4.6 (``"hub"`` + the first 32
hex of a SHA-256), so a change of the formula, which would make the provider create a second Store
or POS for the same link or register, fails here first.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from apps.integrations.domain.external_keys import pos_key, store_key

INTEGRATION = uuid.UUID("11111111-1111-4111-8111-111111111111")
BRANCH = uuid.UUID("22222222-2222-4222-8222-222222222222")
BACKEND_DIR = Path(__file__).resolve().parents[3]
KEY = re.compile(r"hub[0-9a-f]{32}")


def expected(*parts: str) -> str:
    material = "|".join(("cpu-external-key-v1", *parts)).encode()
    return "hub" + hashlib.sha256(material).hexdigest()[:32]


def test_RN_INT_23_store_key_stable_and_opaque() -> None:
    key = store_key(INTEGRATION, BRANCH)

    assert key == store_key(INTEGRATION, BRANCH)
    assert key == expected("store", str(INTEGRATION), str(BRANCH))
    assert KEY.fullmatch(key)
    for readable in (str(INTEGRATION), str(BRANCH), INTEGRATION.hex[:8], BRANCH.hex[:8]):
        assert readable not in key
    # Another branch or integration is another Store.
    assert key != store_key(INTEGRATION, uuid.uuid4())
    assert key != store_key(uuid.uuid4(), BRANCH)
    assert key != store_key(BRANCH, INTEGRATION)


def test_RN_INT_12_pos_key_stable_and_opaque() -> None:
    key = pos_key(INTEGRATION, BRANCH, "Caja 1")

    assert key == pos_key(INTEGRATION, BRANCH, "Caja 1")
    assert key == expected("pos", str(INTEGRATION), str(BRANCH), "caja 1")
    assert KEY.fullmatch(key)
    assert "caja" not in key.lower().removeprefix("hub")
    # The same register name as the unique constraint sees it is the same POS.
    assert key == pos_key(INTEGRATION, BRANCH, "  CAJA 1 ")
    assert key != pos_key(INTEGRATION, BRANCH, "Caja 2")
    assert key != pos_key(INTEGRATION, uuid.uuid4(), "Caja 1")
    # A Store and a POS never share a key.
    assert key != store_key(INTEGRATION, BRANCH)


def test_RN_INT_12_keys_are_the_same_in_another_process() -> None:
    """Stable across processes: no salt, no hash randomization (a retry may run elsewhere)."""
    code = (
        "import uuid; from apps.integrations.domain.external_keys import pos_key, store_key; "
        f"i, b = uuid.UUID('{INTEGRATION}'), uuid.UUID('{BRANCH}'); "
        "print(store_key(i, b)); print(pos_key(i, b, 'Caja 1'))"
    )
    result = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )

    assert result.stdout.split() == [
        store_key(INTEGRATION, BRANCH),
        pos_key(INTEGRATION, BRANCH, "Caja 1"),
    ]


@pytest.mark.parametrize("bad", [str(INTEGRATION), None, INTEGRATION.int])
def test_RN_INT_23_keys_need_uuids(bad: object) -> None:
    with pytest.raises(TypeError):
        store_key(bad, BRANCH)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        pos_key(INTEGRATION, bad, "Caja 1")  # type: ignore[arg-type]
