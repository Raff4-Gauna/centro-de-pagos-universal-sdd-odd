"""Fixtures of the secret suite: the spy adapter registered and everything the code says, kept."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest
import structlog
from django.core.cache import cache
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from tests.fakes.engine import registry_override
from tests.integrations.security.leaks import LogWatch, SpyAdapter, Watch
from tests.integrations.security.scene import Scene


@pytest.fixture(autouse=True)
def spy_registered(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    world.reset()
    SpyAdapter.received.clear()
    cache.clear()  # the throttle of test-connection
    with registry_override(SpyAdapter):
        yield
    world.reset()
    SpyAdapter.received.clear()
    cache.clear()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """As in ``test_webhook_key_regenerate.py``: no logger cached before ``tests/tenancy``."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def watch(capsys: pytest.CaptureFixture[str]) -> Iterator[Watch]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    handler, root = LogWatch(), logging.getLogger()
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    capsys.readouterr()
    yield Watch(capsys, handler, sink)
    root.setLevel(level)
    root.removeHandler(handler)
    sink.clear()


@pytest.fixture
def scene(client: Client, watch: Watch) -> Scene:
    return Scene(client, watch)
