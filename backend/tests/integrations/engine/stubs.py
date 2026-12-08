"""Minimal adapter to test the template methods of ``BaseAdapter`` (SPEC-03). No DB, no network."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from apps.integrations.engine import (
    BaseAdapter,
    ConnectionStatus,
    Credentials,
    FieldSchema,
    IntegrationContext,
    Operation,
    ProviderEnvironment,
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
