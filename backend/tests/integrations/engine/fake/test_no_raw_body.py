"""The raw body of the fake provider never reaches a DTO (SPEC-03 AC-ENG-23; RN-ENG-18, Q-320).

Every simulated answer carries ``RAW_MARKER`` in a field the contract doesn't have.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from apps.integrations import engine
from apps.integrations.engine import EventKind, Operation
from apps.integrations.providers.fake import webhooks
from apps.integrations.providers.fake.adapter import account_of
from apps.integrations.providers.fake.world import RAW_MARKER, world
from tests.integrations.engine.fake.helpers import charge_in, fake
from tests.integrations.engine.stubs import KEY


def values(dto: object) -> list[Any]:
    """Every value inside ``dto``, nested DTOs and tuples included."""
    found: list[Any] = [dto]
    if is_dataclass(dto):
        for field in fields(dto):
            found += values(getattr(dto, field.name))
    elif isinstance(dto, tuple):
        for item in dto:
            found += values(item)
    return found


def leaks(dto: object) -> list[str]:
    return [repr(value) for value in values(dto) if RAW_MARKER in f"{value!r} {value!s}"]


def test_AC_ENG_23_marker_absent_from_charge_refund_event_and_repr() -> None:
    created = charge_in("paid")
    ref = created.provider_ref
    refund = fake().refund(ref, Decimal("500.25"), KEY)
    charge = fake().get_charge(ref)
    found = fake().find_charge(charge.external_reference)
    sent = datetime(2026, 12, 9, 12, tzinfo=UTC)
    raw = webhooks.notice(
        "fake-secret-one", sent, event_id="evt-1", kind=EventKind.CHARGE, ref=ref.value
    )[1]
    event = fake().parse_webhook(raw)

    # The provider did answer with the marker: the test isn't empty.
    answer = world.read_charge(Operation.GET_CHARGE, account_of("fake-valid-1"), "id", ref.value)
    assert answer is not None
    assert RAW_MARKER in repr(answer)
    assert RAW_MARKER.encode() in raw

    assert charge.refunds == (refund,)
    for dto in (created, charge, found, refund, event):
        assert isinstance(dto, engine.ChargeResult | engine.RefundResult | engine.ProviderEvent)
        assert leaks(dto) == []
    assert leaks(fake().test_connection()) == []  # RN-ENG-18 also names ``ConnectionStatus``
