"""Minimal adapter to test the template methods of ``BaseAdapter`` (SPEC-03). No DB, no network."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from structlog.testing import capture_logs

from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    ChargeResult,
    ConnectionStatus,
    Credentials,
    FieldSchema,
    IntegrationContext,
    Operation,
    ProviderEnvironment,
    ProviderRef,
)


def make_context() -> IntegrationContext:
    return IntegrationContext(
        integration_id=UUID(int=1),
        organization_id=UUID(int=2),
        environment=ProviderEnvironment.TEST,
        account_id=None,
        credentials=Credentials({}),
        configuration={},
    )


class StubAdapter(BaseAdapter):
    """No capabilities. Each hook records its call and returns, or raises, its ``outcomes``."""

    provider_code = "stub"
    display_name = "Stub"
    environments = frozenset(ProviderEnvironment)
    capabilities = frozenset()
    field_schema = FieldSchema()

    def __init__(self, context: IntegrationContext, **outcomes: object) -> None:
        super().__init__(context)
        self.outcomes = outcomes  # by operation name
        self.calls: list[tuple[Operation, tuple[object, ...]]] = []

    def _play(self, operation: Operation, *args: object) -> Any:
        self.calls.append((operation, args))
        if operation not in self.outcomes:
            # Not an ``Exception``: the engine can't wrap it as an adapter error.
            pytest.fail(f"unexpected call to the hook of {operation.value}")
        outcome = self.outcomes[operation]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    def _test_connection(self) -> ConnectionStatus:
        status: ConnectionStatus = self._play(Operation.TEST_CONNECTION)
        return status

    def _get_charge(self, ref: ProviderRef) -> ChargeResult:
        charge: ChargeResult = self._play(Operation.GET_CHARGE, ref)
        return charge

    def _find_charge(self, external_reference: str) -> ChargeResult | None:
        charge: ChargeResult | None = self._play(Operation.FIND_CHARGE, external_reference)
        return charge


class ChargeStub(StubAdapter):
    """Every capability."""

    capabilities = frozenset(Capability)


def rejected_before_hook[E: Exception](
    error: type[E], adapter: StubAdapter, operation: Operation, *args: object
) -> E:
    """The ``error`` that ``operation`` raises without running, nor logging, the hook."""
    with capture_logs() as logs, pytest.raises(error) as caught:
        getattr(adapter, operation)(*args)
    assert adapter.calls == []
    assert logs == []
    return caught.value
