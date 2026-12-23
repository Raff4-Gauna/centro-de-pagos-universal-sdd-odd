"""One harness per provider code: how the contract suite drives that adapter (SPEC-03 design §9).

The cases (``cases.py``) only talk to a harness, so the same ones run on every registered adapter
(RN-ENG-21). An adapter without a harness makes the suite fail. A real adapter's harness (SPEC-05)
answers from its sandbox fixtures through a recording transport and counts as a write every
request with a writing method (or ``mutating=True`` in its ``integrations.provider_request``).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from django.conf import settings
from django.utils.module_loading import import_string

from apps.integrations import engine
from apps.integrations.engine import BaseAdapter, EventKind, FieldSection, Operation, StoredValue
from apps.integrations.providers.fake import webhooks
from apps.integrations.providers.fake.adapter import FakeAdapter, account_of
from apps.integrations.providers.fake.world import RAW_MARKER, ChargeOutcome, world
from tests.integrations.engine.stubs import KEY, make_context, make_request

_ENSURES = frozenset({Operation.ENSURE_STORE, Operation.ENSURE_POS})
SENT = datetime(2026, 12, 9, 12, tzinfo=UTC)
OTHER_KEY, CANCEL_KEY = str(UUID(int=0xDEF)), str(UUID(int=0xCA9))


@dataclass(frozen=True, slots=True)
class StoredSample:
    """What SPEC-04 keeps of one schema version: the non-secret values of every section and the
    names of the sealed secrets (never their values). Synthetic: nothing of ``context/09``/``10``.
    """

    sections: Mapping[FieldSection, Mapping[str, StoredValue]]
    secret_names: frozenset[str] = field(default_factory=frozenset)


class Harness(Protocol):
    """What the suite needs from a provider; nothing of it reaches a real network."""

    adapter_class: type[BaseAdapter]
    raw_marker: str  # in every simulated answer, in a field the contract doesn't have

    def reset(self) -> None:
        """Forget every resource and recorded write."""

    def adapter(self) -> BaseAdapter:
        """An adapter with valid credentials, a webhook secret included if it declares webhooks."""

    def writes(self) -> tuple[object, ...]:
        """What changed at the provider since ``reset``, in order."""

    def store_data(self) -> Mapping[str, object]:
        """Valid ``EnsureStore.data`` (its ``branch_link`` section)."""

    def signed_notice(self, now: datetime) -> tuple[dict[str, str], bytes]:
        """Headers and body of an authentic notice sent at ``now``."""

    def results(self) -> tuple[object, ...]:
        """Every result DTO the adapter declares (charges, a cancel, a refund, an event), each
        read from a simulated answer that carries ``raw_marker``."""

    def raw_answers(self) -> tuple[str | bytes, ...]:
        """The raw answers behind the last ``results``: the case checks they had the marker,
        so that a harness without it can't pass in silence."""

    def stored_samples(self) -> Mapping[int, StoredSample]:
        """A stored sample for each schema version, from 1 to the adapter's (AC-ENG-37)."""


class FakeHarness:
    adapter_class: type[BaseAdapter] = FakeAdapter
    raw_marker = RAW_MARKER
    _secret = "fake-secret-one"  # noqa: S105 - a value the fake accepts, not a credential
    _token = "fake-valid-1"  # noqa: S105 - idem

    def __init__(self) -> None:
        self._raw: tuple[str | bytes, ...] = ()

    def reset(self) -> None:
        world.reset()
        self._raw = ()

    def adapter(self) -> BaseAdapter:
        values = {"api_token": self._token, "webhook_secret": self._secret}
        return FakeAdapter(replace(make_context(), credentials=engine.Credentials(values)))

    def writes(self) -> tuple[object, ...]:
        # An ``ensure_*`` that found its resource is mutating but wrote nothing.
        return tuple(
            record
            for record in world.operations
            if record.created or (record.mutating and record.operation not in _ENSURES)
        )

    def store_data(self) -> Mapping[str, object]:
        return {"location": "Centro"}

    def signed_notice(self, now: datetime) -> tuple[dict[str, str], bytes]:
        return webhooks.notice(
            self._secret,
            now,
            event_id="evt-1",
            kind=EventKind.CHARGE,
            ref="fake-chg-1",
            account="fake-acct-1",
        )

    def results(self) -> tuple[object, ...]:
        world.script(Operation.CREATE_CHARGE, ChargeOutcome(changes={"state": "paid"}))
        created = self.adapter().create_charge(make_request())
        refund = self.adapter().refund(created.provider_ref, Decimal("500.25"), KEY)
        charge = self.adapter().get_charge(created.provider_ref)
        found = self.adapter().find_charge(created.external_reference)
        second = make_request(external_reference="chg_02", idempotency_key=OTHER_KEY)
        pending = self.adapter().create_charge(second)
        canceled = self.adapter().cancel_charge(pending.provider_ref, CANCEL_KEY)
        body = self.signed_notice(SENT)[1]
        event = self.adapter().parse_webhook(body)
        account = account_of(self._token)
        answers = [
            world.read_charge(Operation.GET_CHARGE, account, "id", each.provider_ref.value)
            for each in (charge, canceled)
        ]
        self._raw = (*(repr(answer) for answer in answers), body)
        return created, refund, charge, found, pending, canceled, event

    def raw_answers(self) -> tuple[str | bytes, ...]:
        return self._raw

    def stored_samples(self) -> Mapping[int, StoredSample]:
        # Version 1, the only one of the fake: what its schema stores, every optional field set.
        sections: dict[FieldSection, Mapping[str, StoredValue]] = {
            FieldSection.CREDENTIALS: {},
            FieldSection.CONFIGURATION: {
                "statement_label": "fake label",
                "max_items": 10,
                "amount_hint": "12.50",
            },
            FieldSection.BRANCH_LINK: {"location": "Centro"},
        }
        return {1: StoredSample(sections, frozenset({"api_token", "webhook_secret"}))}


HARNESSES: Mapping[str, Harness] = {"fake": FakeHarness()}


def contract_adapters() -> dict[str, type[BaseAdapter]]:
    """Every adapter of ``settings.INTEGRATIONS_PROVIDERS`` and the fake, by code."""
    adapters: dict[str, type[BaseAdapter]] = {"fake": FakeAdapter}
    for path in settings.INTEGRATIONS_PROVIDERS:
        adapter_class = import_string(path)
        adapters[adapter_class.provider_code] = adapter_class
    return adapters


def missing_harnesses() -> frozenset[str]:
    """Codes of the suite without a harness (RN-ENG-21)."""
    return frozenset(contract_adapters()) - HARNESSES.keys()
