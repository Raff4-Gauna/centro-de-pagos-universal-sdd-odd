"""Every test of the fake provider starts and ends with an empty ``world``."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from apps.integrations.providers.fake.world import world


@pytest.fixture(autouse=True)
def _empty_world() -> Iterator[None]:
    world.reset()
    yield
    world.reset()
