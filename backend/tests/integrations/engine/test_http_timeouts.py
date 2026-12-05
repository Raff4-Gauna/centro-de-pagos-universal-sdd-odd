"""``HttpTimeouts`` validation (SPEC-03, design.md §3.5); the client comes later. Pure."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest

from apps.integrations.engine import EngineConfigurationError, HttpTimeouts

VALID = {
    "connect": timedelta(seconds=3),
    "read": timedelta(seconds=10),
    "write": timedelta(seconds=10),
    "pool": timedelta(seconds=2),
}


@pytest.mark.parametrize("name", list(VALID))
@pytest.mark.parametrize("bad", [None, timedelta(0), timedelta(seconds=-1), 3.0, 3])
def test_AC_ENG_08_http_timeouts_require_four_positive_values(name: str, bad: object) -> None:
    timeouts = HttpTimeouts(**VALID)
    assert dataclasses.asdict(timeouts) == VALID
    with pytest.raises(EngineConfigurationError, match=f"^http_timeouts.{name}: "):
        HttpTimeouts(**{**VALID, name: bad})  # type: ignore[arg-type]
    missing = {key: value for key, value in VALID.items() if key != name}
    with pytest.raises(TypeError):
        HttpTimeouts(**missing)
