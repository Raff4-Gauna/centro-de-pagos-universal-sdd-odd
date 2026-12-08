"""``BaseAdapter``: construction, guarded templates, ``test_connection`` (SPEC-03 design §3.4)."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import BaseAdapter, Capability, ChargeMethod, Operation
from apps.integrations.engine import ConnectionResult as Result
from apps.integrations.engine import ConnectionStatus as Status
from apps.integrations.engine.adapter_core import require_capability
from tests.integrations.engine.stubs import StubAdapter, make_context

CONNECTED = Status(Result.CONNECTED, account_id="fake-account-1")


def stub(outcome: object) -> StubAdapter:
    return StubAdapter(make_context(), test_connection=outcome)


def assert_converted(error: engine.IntegrationError, result: Result) -> None:
    """``error`` becomes ``result`` with its reason, and the log still says the call failed."""
    with capture_logs() as logs:
        assert stub(error).test_connection() == Status(result, reason=error.reason)
    assert [(log["outcome"], log["reason"]) for log in logs] == [("error", error.reason.value)]


def test_AC_ENG_16_test_connection_without_capabilities() -> None:
    adapter = stub(CONNECTED)
    assert adapter.capabilities == frozenset()
    with capture_logs() as logs:
        assert adapter.test_connection() is CONNECTED
    assert adapter.calls == [(Operation.TEST_CONNECTION, ())]
    (log,) = logs
    assert (log["operation"], log["outcome"]) == ("test_connection", "ok")
    assert (log["provider_code"], log["integration_id"]) == ("stub", str(UUID(int=1)))


@pytest.mark.parametrize(
    ("operation", "method", "capability"),
    [
        (Operation.REFUND, None, Capability.REFUND),
        (Operation.CREATE_CHARGE, ChargeMethod.QR, Capability.QR_PAYMENT),
        (Operation.CREATE_CHARGE, ChargeMethod.POS, Capability.POS_PAYMENT),
    ],
)
def test_RN_ENG_02_missing_capability_is_rejected(
    operation: Operation, method: ChargeMethod | None, capability: Capability
) -> None:
    class Declares(StubAdapter):
        capabilities = frozenset({capability})

    class Lacks(StubAdapter):
        capabilities = frozenset(Capability) - {capability}

    require_capability(Declares, operation, method)
    with pytest.raises(engine.CapabilityNotSupported) as caught:
        require_capability(Lacks, operation, method)
    assert (caught.value.capability, caught.value.operation) == (capability, operation)
    assert caught.value.provider_code == "stub"
    with pytest.raises(KeyError):  # without its method, create_charge never passes
        require_capability(Declares, Operation.CREATE_CHARGE)


def test_AC_ENG_10_auth_error_becomes_auth_invalid() -> None:
    for reason in (None, engine.ErrorReason.TIMEOUT):
        error = engine.ProviderAuthError(provider_code="stub", reason=reason)
        assert_converted(error, Result.AUTH_INVALID)


@pytest.mark.parametrize("error_class", [engine.ProviderUnavailable, engine.ProviderRateLimited])
def test_AC_ENG_10_unavailable_or_rate_limited_becomes_unreachable(
    error_class: type[engine.IntegrationError],
) -> None:
    for reason in (None, engine.ErrorReason.TIMEOUT):
        assert_converted(error_class(provider_code="stub", reason=reason), Result.UNREACHABLE)


def test_RF_ENG_07_other_errors_propagate() -> None:
    taxonomy = (engine.ProviderValidationError, engine.ProviderNotFound, engine.ProviderUnknown)
    for error in (*(cls(provider_code="stub") for cls in taxonomy), KeyError("bug")):
        with pytest.raises(type(error)) as caught:
            stub(error).test_connection()
        assert caught.value is error


def test_RF_ENG_07_result_of_another_type_is_a_contract_error() -> None:
    with capture_logs() as logs, pytest.raises(engine.AdapterContractError):
        stub({"result": "connected"}).test_connection()
    assert [log["outcome"] for log in logs] == ["error"]


@pytest.mark.parametrize("result", [Result.AUTH_INVALID, Result.UNREACHABLE])
def test_RF_ENG_07_returned_failure_is_a_contract_error(result: Result) -> None:
    """The hook raises its failures: returned, they would be logged as ``ok`` (Q-332)."""
    returned = Status(result, reason=engine.ErrorReason.TIMEOUT)
    with capture_logs() as logs, pytest.raises(engine.AdapterContractError):
        stub(returned).test_connection()
    assert [log["outcome"] for log in logs] == ["error"]


@pytest.mark.parametrize("name", list(Operation))
def test_RN_ENG_02_subclass_cannot_override_a_template(name: str) -> None:
    body = {str(name): lambda self: CONNECTED}
    mixin = type("Mixin", (), body)
    cases: Any = (((BaseAdapter,), body), ((StubAdapter,), body), ((mixin, StubAdapter), {}))
    for bases, members in cases:
        with pytest.raises(TypeError, match=rf"^Bad\.{name}: "):
            type("Bad", bases, members)


def test_AC_ENG_31_default_provider_idempotency_value_is_identity() -> None:
    key = str(UUID(int=0xABC))
    assert StubAdapter.provider_idempotency_value(key) == key


def test_RF_ENG_06_validate_fields_default_is_empty() -> None:
    environment = engine.ProviderEnvironment.TEST
    for section in engine.FieldSection:
        assert StubAdapter.validate_fields(section, {"any": "x"}, environment=environment) == ()
    # Unlike a template, the pure class methods can be overridden.
    type("Custom", (StubAdapter,), {"validate_fields": None, "provider_idempotency_value": None})


def test_RN_ENG_03_constructor_requires_integration_context() -> None:
    context = make_context()
    adapter = StubAdapter(context)
    assert adapter.context is context
    assert adapter.calls == []
    with pytest.raises(engine.ContractValueError, match=r"^context: "):
        StubAdapter(cast(Any, {"integration_id": UUID(int=1)}))


def test_RN_ENG_02_optional_declarations_have_defaults() -> None:
    assert (BaseAdapter.list_limit, BaseAdapter.supported_currencies) == (500, frozenset())
    assert BaseAdapter.charge_expiration is BaseAdapter.webhook_max_age is None
    assert BaseAdapter.http_timeouts is None
