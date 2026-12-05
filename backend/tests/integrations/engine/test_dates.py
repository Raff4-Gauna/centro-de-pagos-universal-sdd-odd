"""UTC datetimes and duration ranges (SPEC-03, design.md §3.5; RN-ENG-15). Pure."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.integrations.engine import (
    ContractValueError,
    DurationRange,
    EngineConfigurationError,
    require_utc,
)


def test_AC_ENG_19_require_utc_rejects_naive_and_offset() -> None:
    aware = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    assert require_utc(aware) is aware
    zero_offset = datetime(2026, 12, 5, 12, 0, tzinfo=timezone(timedelta(0)))
    assert require_utc(zero_offset) is zero_offset
    naive = datetime(2026, 12, 5, 12, 0)  # noqa: DTZ001 - the naive case under test
    buenos_aires = datetime(2026, 12, 5, 9, 0, tzinfo=timezone(timedelta(hours=-3)))
    message = r"^datetime: must be an aware datetime in UTC$"
    for value in (naive, buenos_aires, "2026-12-05T12:00:00Z", None):
        with pytest.raises(ContractValueError, match=message):
            require_utc(value)


def test_RN_ENG_15_duration_range_bounds() -> None:
    expiration = DurationRange(timedelta(seconds=30), timedelta(hours=3))
    assert expiration.contains(timedelta(seconds=30))
    assert expiration.contains(timedelta(hours=3))
    assert not expiration.contains(timedelta(seconds=29))
    assert not expiration.contains(timedelta(hours=3, microseconds=1))
    assert DurationRange(timedelta(minutes=5), timedelta(minutes=5)).contains(timedelta(minutes=5))
    hour = timedelta(hours=1)
    for low, high in ((timedelta(0), hour), (-hour, hour), (2 * hour, hour), (30, hour)):
        with pytest.raises(EngineConfigurationError):
            DurationRange(low, high)  # type: ignore[arg-type]
