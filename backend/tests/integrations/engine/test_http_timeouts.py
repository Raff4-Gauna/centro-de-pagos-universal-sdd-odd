"""``HttpTimeouts`` validation (SPEC-03, design.md §3.5, §3.13). Pure."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest

from apps.integrations.engine import MAX_OPERATION_TIME, EngineConfigurationError, HttpTimeouts

PHASES = {
    "connect": timedelta(seconds=3),
    "read": timedelta(seconds=10),
    "write": timedelta(seconds=10),
    "pool": timedelta(seconds=2),
}
VALID = {**PHASES, "operation": timedelta(seconds=20)}
BAD = [None, timedelta(0), timedelta(seconds=-1), 3.0, 3]


@pytest.mark.parametrize("name", list(PHASES))
@pytest.mark.parametrize("bad", BAD)
def test_AC_ENG_08_http_timeouts_require_four_positive_values(name: str, bad: object) -> None:
    timeouts = HttpTimeouts(**VALID)
    assert dataclasses.asdict(timeouts) == VALID
    with pytest.raises(EngineConfigurationError, match=f"^http_timeouts.{name}: "):
        HttpTimeouts(**{**VALID, name: bad})  # type: ignore[arg-type]
    missing = {key: value for key, value in VALID.items() if key != name}
    with pytest.raises(TypeError):
        HttpTimeouts(**missing)


@pytest.mark.parametrize("bad", BAD)
def test_RNF_ENG_01_http_timeouts_operation_must_be_positive(bad: object) -> None:
    with pytest.raises(EngineConfigurationError, match=r"^http_timeouts\.operation: ") as caught:
        HttpTimeouts(**{**VALID, "operation": bad})  # type: ignore[arg-type]
    assert str(bad) not in str(caught.value).partition(": ")[2]  # names the field, not the value
    with pytest.raises(TypeError):  # required: no default
        HttpTimeouts(**PHASES)


def test_AC_ENG_36_operation_over_engine_max_rejected() -> None:
    at_max = HttpTimeouts(**{**VALID, "operation": MAX_OPERATION_TIME})
    assert at_max.operation == MAX_OPERATION_TIME
    over = MAX_OPERATION_TIME + timedelta(microseconds=1)
    for value in (over, timedelta(minutes=5)):
        with pytest.raises(EngineConfigurationError, match=r"^http_timeouts\.operation: "):
            HttpTimeouts(**{**VALID, "operation": value})


def test_RNF_ENG_01_engine_max_is_30_seconds() -> None:
    assert timedelta(seconds=30) == MAX_OPERATION_TIME
    assert type(MAX_OPERATION_TIME) is timedelta
    # No relation to the phases is demanded: they are not trimmed, the limit cuts from outside.
    long_phases = dict.fromkeys(PHASES, timedelta(seconds=60))
    assert HttpTimeouts(**long_phases, operation=timedelta(seconds=1)).read == timedelta(minutes=1)
