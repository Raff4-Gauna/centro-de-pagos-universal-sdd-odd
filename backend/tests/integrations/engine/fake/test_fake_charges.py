"""``FakeAdapter``: create, read and find charges (SPEC-03 design §3.9). No DB, no network."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from time import sleep
from typing import Any
from uuid import UUID

import pytest
from structlog.testing import capture_logs

from apps.integrations import engine
from apps.integrations.engine import ChargeMethod, ErrorReason, Operation, ProviderRef
from apps.integrations.providers.fake import world as world_module
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import ChargeOutcome, Outcome, world
from tests.integrations.engine.stubs import KEY, make_context, make_request

OTHER_KEY = str(UUID(int=0xDEF))
CONNECTED = engine.ConnectionStatus(engine.ConnectionResult.CONNECTED, account_id="fake-acct-a")
CREATE, GET, FIND = Operation.CREATE_CHARGE, Operation.GET_CHARGE, Operation.FIND_CHARGE


def fake(cls: type[FakeAdapter] = FakeAdapter, token: str = "fake-valid-1") -> FakeAdapter:  # noqa: S107
    credentials = engine.Credentials({"api_token": token})
    return cls(replace(make_context(), credentials=credentials))


def timeout() -> engine.ProviderUnknown:
    return engine.ProviderUnknown(provider_code="fake", reason=ErrorReason.TIMEOUT)


def created() -> list[bool]:
    """Of each ``create_charge`` the provider received, whether it made a charge."""
    return [record.created for record in world.operations if record.operation is CREATE]


def test_RF_ENG_05_created_charge_is_read_and_found() -> None:
    before = datetime.now(UTC)
    charge = fake().create_charge(make_request(amount=Decimal("1500.37")))
    assert (charge.status, charge.external_reference) == (engine.ProviderStatus.PENDING, "chg_01")
    assert (charge.amount, charge.currency) == (Decimal("1500.37"), "ARS")
    assert charge.expires_at is not None
    assert before <= charge.expires_at - timedelta(minutes=30) <= datetime.now(UTC)
    assert charge.qr_data
    assert fake().get_charge(charge.provider_ref) == charge
    assert fake().find_charge("chg_01") == charge
    records = [
        (record.operation, record.idempotency_value, record.provider_ref, record.created)
        for record in world.operations
    ]
    ref = charge.provider_ref
    assert records == [(CREATE, KEY, ref, True), (GET, None, ref, False), (FIND, None, None, False)]
    pos = make_request(method=ChargeMethod.POS, idempotency_key=OTHER_KEY)
    assert fake().create_charge(pos).qr_data is None


def test_RF_ENG_05_charges_belong_to_the_account() -> None:
    charge = fake().create_charge(make_request())
    other = fake(token="fake-valid-2")  # noqa: S106
    assert other.find_charge("chg_01") is None
    with pytest.raises(engine.ProviderNotFound):
        other.get_charge(charge.provider_ref)
    assert other.create_charge(make_request()).provider_ref != charge.provider_ref


def test_AC_ENG_06_retry_with_same_key_after_ambiguous_timeout_returns_same_result() -> None:
    world.script(CREATE, ChargeOutcome(lost=timeout()))
    with pytest.raises(engine.ProviderUnknown) as caught:
        fake().create_charge(make_request())
    assert caught.value.reason is ErrorReason.TIMEOUT
    charge = fake().create_charge(make_request())
    assert fake().create_charge(make_request()) == charge
    assert created() == [True, False, False]
    assert {record.provider_ref for record in world.operations} == {charge.provider_ref}


def test_RN_ENG_06_same_key_at_once_creates_one_charge(monkeypatch: pytest.MonkeyPatch) -> None:
    new_charge, start = world_module._new_charge, Barrier(2)

    def slowly(order: world_module.Body, expires_in: timedelta) -> world_module.Body:
        sleep(0.1)  # enough for the other thread to look for the key too
        return new_charge(order, expires_in)

    def create(_: int) -> engine.ChargeResult:
        start.wait(timeout=5)
        return fake().create_charge(make_request())

    monkeypatch.setattr(world_module, "_new_charge", slowly)
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(create, range(2))
    assert first == second
    assert sorted(created()) == [False, True]


@pytest.mark.parametrize("was_created", [True, False])
def test_AC_ENG_21_find_charge_after_ambiguous_timeout(was_created: bool) -> None:
    world.script(CREATE, ChargeOutcome(lost=timeout()) if was_created else timeout())
    with pytest.raises(engine.ProviderUnknown):
        fake().create_charge(make_request())
    found = fake().find_charge("chg_01")
    assert (found is not None) is was_created
    assert created() == [was_created]
    charge = fake().create_charge(make_request())  # the retry finds it, or creates the first one
    assert found in (None, charge)
    assert created() == [was_created, not was_created]


def test_RN_ENG_11_find_charge_with_several_matches_is_ambiguous() -> None:
    charges = [fake().create_charge(make_request(idempotency_key=key)) for key in (KEY, OTHER_KEY)]
    with pytest.raises(engine.ProviderUnknown) as caught:
        fake().find_charge("chg_01")
    assert (caught.value.reason, caught.value.retryable) == (ErrorReason.EXISTENCE_AMBIGUOUS, False)
    assert [fake().get_charge(charge.provider_ref) for charge in charges] == charges


def test_AC_ENG_18_ars_only_fake_rejects_usd_without_calls() -> None:
    with pytest.raises(engine.ProviderValidationError) as caught:
        fake().create_charge(make_request(currency="USD"))
    assert caught.value.reason is ErrorReason.CURRENCY_NOT_SUPPORTED
    assert world.operations == []


def test_AC_ENG_18_reported_amount_differs_from_requested() -> None:
    world.script(CREATE, ChargeOutcome(changes={"total": "1400.25", "currency": "USD"}))
    charge = fake().create_charge(make_request(amount=Decimal("1500.00")))
    assert (charge.amount, charge.currency) == (Decimal("1400.25"), "USD")
    world.script(GET, ChargeOutcome(changes={"total": "1300.00"}))
    assert fake().get_charge(charge.provider_ref).amount == Decimal("1300.00")
    assert fake().get_charge(charge.provider_ref) == charge  # only that answer changed


@pytest.mark.parametrize("expires_in", [timedelta(seconds=29), timedelta(hours=3, seconds=1)])
def test_AC_ENG_19_out_of_range_expiration_rejected_without_calls(expires_in: timedelta) -> None:
    with pytest.raises(engine.ProviderValidationError) as caught:
        fake().create_charge(make_request(expires_in=expires_in))
    assert caught.value.reason is ErrorReason.EXPIRATION_OUT_OF_RANGE
    assert world.operations == []


def test_AC_ENG_19_fake_own_expiration_is_aware_utc() -> None:
    world.script(CREATE, ChargeOutcome(changes={"expires": "2030-01-01T09:00:00-03:00"}))
    expires_at = fake().create_charge(make_request()).expires_at
    assert expires_at == datetime(2030, 1, 1, 12, tzinfo=UTC)
    assert expires_at.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "change",
    [
        {"amount": Decimal("1500.01")},
        {"currency": "USD"},
        {"method": ChargeMethod.POS},
        {"external_reference": "chg_02"},
        {"expires_in": timedelta(minutes=31)},
        {"pos_ref": ProviderRef("pos-1")},
        {"description": "Otro"},
    ],
)
def test_AC_ENG_25_same_key_other_body_is_idempotency_conflict_with_alert(
    change: dict[str, Any],
) -> None:
    variant = fake_adapter_class(supported_currencies=frozenset({"ARS", "USD"}))
    fake(variant).create_charge(make_request())
    with capture_logs() as logs, pytest.raises(engine.ProviderValidationError) as caught:
        fake(variant).create_charge(make_request(**change))
    assert (caught.value.reason, caught.value.retryable) == (
        ErrorReason.IDEMPOTENCY_CONFLICT,
        False,
    )
    assert [log["reason"] for log in logs if log.get("alert")] == ["idempotency_conflict"]
    assert created() == [True, False]


def test_AC_ENG_34_fake_requires_pos_ref_for_qr() -> None:
    strict = fake_adapter_class(qr_requires_pos_ref=True)
    with pytest.raises(engine.ProviderValidationError) as caught:
        fake(strict).create_charge(make_request())
    assert caught.value.reason is ErrorReason.POS_REF_REQUIRED
    assert world.operations == []
    fake(strict).create_charge(make_request(pos_ref=ProviderRef("pos-1")))
    fake(strict).create_charge(make_request(method=ChargeMethod.POS, idempotency_key=OTHER_KEY))
    assert created() == [True, True]


def test_RF_ENG_05_default_charge_declarations() -> None:
    capability = engine.Capability
    charges = {capability.QR_PAYMENT, capability.POS_PAYMENT, capability.PAYMENT_STATUS}
    assert charges <= FakeAdapter.capabilities
    assert FakeAdapter.supported_currencies == {"ARS"}
    limits = engine.DurationRange(timedelta(seconds=30), timedelta(hours=3))
    assert FakeAdapter.charge_expiration == limits
    assert not FakeAdapter.qr_requires_pos_ref


def test_RF_ENG_04_unmapped_state_is_unknown() -> None:
    world.script(CREATE, ChargeOutcome(changes={"state": "in_review"}))
    assert fake().create_charge(make_request()).status is engine.ProviderStatus.UNKNOWN


@pytest.mark.parametrize(
    ("operation", "outcome", "message"),
    [
        (Operation.TEST_CONNECTION, ChargeOutcome(), "or a ConnectionStatus"),
        (CREATE, CONNECTED, "or a ChargeOutcome"),
        (GET, ChargeOutcome(lost=timeout()), "a read has nothing to lose"),
        (GET, ChargeOutcome(changes={"amount": "1.00"}), "not in a charge: amount"),
    ],
)
def test_RF_ENG_05_impossible_script_is_rejected(
    operation: Operation, outcome: Outcome, message: str
) -> None:
    with pytest.raises(TypeError, match=message):
        world.script(operation, outcome)
