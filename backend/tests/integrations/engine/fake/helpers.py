"""What the tests of the fake's charge operations share."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

from apps.integrations import engine
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import ChargeOutcome, world
from tests.integrations.engine.stubs import make_context, make_request

OTHER_KEY = str(UUID(int=0xDEF))


def fake(cls: type[FakeAdapter] = FakeAdapter, token: str = "fake-valid-1") -> FakeAdapter:  # noqa: S107
    credentials = engine.Credentials({"api_token": token})
    return cls(replace(make_context(), credentials=credentials))


def timeout() -> engine.ProviderUnknown:
    return engine.ProviderUnknown(provider_code="fake", reason=engine.ErrorReason.TIMEOUT)


def charge_in(state: str, **request: Any) -> engine.ChargeResult:
    """A charge that the provider has in ``state``."""
    world.script(engine.Operation.CREATE_CHARGE, ChargeOutcome(changes={"state": state}))
    return fake().create_charge(make_request(**request))
