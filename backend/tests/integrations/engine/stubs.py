"""Minimal adapter to test the template methods of ``BaseAdapter`` (SPEC-03). No DB, no network."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, ClassVar
from uuid import UUID

import pytest
from structlog.testing import capture_logs

from apps.integrations.engine import (
    BaseAdapter,
    Capability,
    ChargeMethod,
    ChargeResult,
    ConnectionStatus,
    CreateChargeRequest,
    Credentials,
    DurationRange,
    EnsurePos,
    EnsureStore,
    FieldSchema,
    IntegrationContext,
    Operation,
    ProviderEnvironment,
    ProviderEvent,
    ProviderPos,
    ProviderRef,
    ProviderStore,
    RefundResult,
)

KEY = str(UUID(int=0xABC))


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

    def _create_charge(self, request: CreateChargeRequest) -> ChargeResult:
        charge: ChargeResult = self._play(Operation.CREATE_CHARGE, request)
        return charge

    def _get_charge(self, ref: ProviderRef) -> ChargeResult:
        charge: ChargeResult = self._play(Operation.GET_CHARGE, ref)
        return charge

    def _find_charge(self, external_reference: str) -> ChargeResult | None:
        charge: ChargeResult | None = self._play(Operation.FIND_CHARGE, external_reference)
        return charge

    def _cancel_charge(self, ref: ProviderRef, idempotency_key: str) -> ChargeResult:
        charge: ChargeResult = self._play(Operation.CANCEL_CHARGE, ref, idempotency_key)
        return charge

    def _refund(self, ref: ProviderRef, amount: Decimal, idempotency_key: str) -> RefundResult:
        refund: RefundResult = self._play(Operation.REFUND, ref, amount, idempotency_key)
        return refund

    def _verify_webhook(
        self, headers: Mapping[str, str], query: Mapping[str, str], raw_body: bytes, now: datetime
    ) -> None:
        result: None = self._play(Operation.VERIFY_WEBHOOK, headers, query, raw_body, now)
        return result

    def _parse_webhook(self, raw_body: bytes) -> ProviderEvent:
        event: ProviderEvent = self._play(Operation.PARSE_WEBHOOK, raw_body)
        return event

    def _list_stores(self) -> tuple[ProviderStore, ...]:
        stores: tuple[ProviderStore, ...] = self._play(Operation.LIST_STORES)
        return stores

    def _list_pos(self, store_ref: ProviderRef | None) -> tuple[ProviderPos, ...]:
        found: tuple[ProviderPos, ...] = self._play(Operation.LIST_POS, store_ref)
        return found

    def _ensure_store(self, request: EnsureStore) -> ProviderRef:
        ref: ProviderRef = self._play(Operation.ENSURE_STORE, request)
        return ref

    def _ensure_pos(self, request: EnsurePos) -> ProviderRef:
        ref: ProviderRef = self._play(Operation.ENSURE_POS, request)
        return ref


class ChargeStub(StubAdapter):
    """Every capability; charges only in ARS, from 1 to 60 minutes."""

    capabilities = frozenset(Capability)
    supported_currencies = frozenset({"ARS"})
    charge_expiration: ClassVar[DurationRange | None] = DurationRange(
        timedelta(minutes=1), timedelta(minutes=60)
    )
    webhook_max_age: ClassVar[timedelta | None] = timedelta(minutes=5)


def make_request(**overrides: Any) -> CreateChargeRequest:
    fields: dict[str, Any] = {
        "method": ChargeMethod.QR,
        "amount": Decimal("1500.00"),
        "currency": "ARS",
        "external_reference": "chg_01",
        "idempotency_key": KEY,
        "expires_in": timedelta(minutes=30),
    }
    return CreateChargeRequest(**(fields | overrides))


def rejected_before_hook[E: Exception](
    error: type[E], adapter: StubAdapter, operation: Operation, *args: object
) -> E:
    """The ``error`` that ``operation`` raises without running, nor logging, the hook."""
    with capture_logs() as logs, pytest.raises(error) as caught:
        getattr(adapter, operation)(*args)
    assert adapter.calls == []
    assert logs == []
    return caught.value
