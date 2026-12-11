"""Fixtures of the cross-tenant suite: the two organizations and a client that never re-raises.

``fake_provider`` registers the fake adapter with its flag on for every test of the suite:
``POST /api/integrations/`` (SPEC-04) answers ``2xx`` on A's own request only with a provider
registered and enabled, and the test settings register none (``INTEGRATIONS_PROVIDERS = ()``).
The registry and the fake's world come back as they were after each test.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
import structlog
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world as fake_world
from apps.integrations.selectors.catalog import provider_flag
from tests.cross_tenant.harness import World, build_world
from tests.cross_tenant.registry import load
from tests.fakes.engine import registry_override


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """The suite runs before ``tests/logging`` and ``tests/tenancy``: it must not cache loggers.

    With ``cache_logger_on_first_use`` a logger keeps the processor list of its first call. The
    logging tests then configure a new list, and a logger cached here (``tenancy.access_denied``)
    would never reach a later ``capture_logs``.
    """
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture(autouse=True)
def fake_provider(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    fake_world.reset()
    with registry_override(FakeAdapter):
        yield
    fake_world.reset()


@pytest.fixture
def world(db: None) -> World:
    return build_world(load().seeds)


@pytest.fixture
def xt_client() -> Client:
    """A view that skips the guard may raise: the suite reads the ``500``, not the traceback."""
    return Client(raise_request_exception=False)
