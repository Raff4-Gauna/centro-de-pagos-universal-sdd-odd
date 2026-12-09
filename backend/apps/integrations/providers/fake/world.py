"""``FakeWorld``: what the fake provider remembers and what it answers next (SPEC-03 design §3.9).

In memory, one per process and shared by every ``FakeAdapter``: the core builds an adapter per
operation. It never keeps credentials nor a whole request.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from threading import Lock
from types import MappingProxyType
from typing import NamedTuple
from uuid import uuid4

from apps.integrations.engine import ConnectionStatus, Operation, ProviderRef
from apps.integrations.providers.fake.pos import PosDirectory

# A charge or a refund as the provider would send it: text, with names of its own.
type Body = dict[str, str]
_NOTHING: Mapping[str, str] = MappingProxyType({})

# What a script may change in the answer of each operation: all but the ``id``.
_CHARGE = frozenset({"reference", "state", "total", "currency", "expires", "qr", "internal_note"})
CHANGEABLE = {
    Operation.CREATE_CHARGE: _CHARGE,
    Operation.GET_CHARGE: _CHARGE,
    Operation.FIND_CHARGE: _CHARGE,
    Operation.CANCEL_CHARGE: _CHARGE,
    Operation.REFUND: frozenset({"state", "total", "internal_note"}),
    Operation.ENSURE_STORE: frozenset({"name"}),
    Operation.ENSURE_POS: frozenset({"store"}),
}

RAW_MARKER = "fake-raw-marker"  # in every body, in a field the contract doesn't have (AC-ENG-23)


class ChargeAnswer(NamedTuple):
    charge: Body
    refunds: tuple[Body, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ChargeOutcome:
    """An operation on a charge, or an ``ensure_*``, that reaches the provider.

    ``changes`` replaces fields: in a read, of that answer; in a write, of what it makes or of the
    charge it cancels. ``lost`` is raised after the write: it was done but the answer never arrived
    (RN-ENG-11). With nothing to write (a repeated key, a closed charge, a Store that exists)
    ``changes`` has no effect; in an ``ensure_*``, ``lost`` neither.
    """

    changes: Mapping[str, str] = _NOTHING
    lost: Exception | None = None


# What a scripted operation does: raise the exception, without any effect, or answer.
type Outcome = Exception | ConnectionStatus | ChargeOutcome


class KeyReusedError(Exception):
    """The idempotency value was already used with another order."""


class NoChargeError(Exception):
    """The account has no charge with that id."""


class NotRefundableError(Exception):
    """The charge is not paid, or it has less than that left to refund (RN-ENG-16)."""


class SeveralChargesError(Exception):
    """More than one charge of the account matches: none of them is the answer (Q-333)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationRecord:
    """One operation the fake received; ``created`` if it made something new at the provider.

    ``mutating`` is what the operation may do: an ``ensure_*`` that found the resource is too.
    ``provider_ref`` is the charge, Store or POS it made, found or was asked about.
    """

    operation: Operation
    idempotency_value: str | None = None
    provider_ref: ProviderRef | None = None
    created: bool = False

    @property
    def mutating(self) -> bool:
        return self.operation.mutating


class FakeWorld:
    def __init__(self) -> None:
        self.operations: list[OperationRecord] = []
        self._scripts: defaultdict[Operation, deque[Outcome]] = defaultdict(deque)
        # By account: an integration never sees the charges of another one.
        self._charges: defaultdict[str, list[Body]] = defaultdict(list)
        self._refunds: defaultdict[str, list[Body]] = defaultdict(list)  # by id of the charge
        # Account, operation and idempotency value -> hash of the request, what it made.
        self._keys: dict[tuple[str, Operation, str], tuple[str, Body]] = {}
        self._lock = Lock()
        self.pos = PosDirectory(self._lock, self._charge_outcome, self._record)

    def script(self, operation: Operation, outcome: Outcome) -> None:
        """Queue what a later call to ``operation`` does: in order, each outcome once.

        An outcome the operation can't have fails here: there it would look like a provider error.
        """
        if isinstance(outcome, ConnectionStatus):
            fits = operation is Operation.TEST_CONNECTION
        else:
            fits = isinstance(outcome, Exception) or operation in CHANGEABLE
        if not fits:
            raise TypeError(f"{operation.value}: can't have a {type(outcome).__name__}")
        if isinstance(outcome, ChargeOutcome):
            if outcome.lost is not None and not operation.mutating:
                raise TypeError(f"{operation.value}: a read has nothing to lose, script the error")
            if unknown := outcome.changes.keys() - CHANGEABLE[operation]:
                raise TypeError(f"{operation.value}: can't change {', '.join(sorted(unknown))}")
        self._scripts[operation].append(outcome)

    def next_outcome(self, operation: Operation) -> ConnectionStatus | ChargeOutcome | None:
        """Raise or return the next scripted outcome; ``None`` if there is none."""
        try:
            outcome = self._scripts[operation].popleft()
        except IndexError:
            return None
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def create_charge(
        self, account: str, idempotency_value: str, order: Body, expires_in: timedelta
    ) -> ChargeAnswer:
        """The charge of that idempotency value, created if it is new (RN-ENG-06)."""

        def create(changes: Mapping[str, str]) -> Body:
            charge = {**_new_charge(order, expires_in), **changes}
            self._charges[account].append(charge)
            return charge

        request = {**order, "expires_in": str(expires_in)}
        with self._lock:  # two threads with the same key make one charge
            return self._answer(
                self._write(Operation.CREATE_CHARGE, account, idempotency_value, request, create)
            )

    def cancel_charge(self, account: str, idempotency_value: str, charge_id: str) -> ChargeAnswer:
        """Cancel a pending charge; any other one stays as it is (RN-ENG-19)."""

        def cancel(changes: Mapping[str, str]) -> Body:
            charge = self._charge(account, charge_id)
            if charge["state"] == "pending":
                charge.update({"state": "canceled", **changes})
            return charge

        request = {"id": charge_id}
        with self._lock:
            return self._answer(
                self._write(Operation.CANCEL_CHARGE, account, idempotency_value, request, cancel)
            )

    def refund(self, account: str, idempotency_value: str, charge_id: str, amount: Decimal) -> Body:
        """The refund of that idempotency value, made if it is new and the charge has that much."""

        def refund(changes: Mapping[str, str]) -> Body:
            charge, refunds = self._charge(account, charge_id), self._refunds[charge_id]
            total = _number(charge["total"])
            # One still pending or unknown may be done: that money is not there to refund again.
            left = total - _sum(each for each in refunds if each["state"] != "failed")
            if charge["state"] not in {"paid", "partially_refunded"} or amount > left:
                raise NotRefundableError
            made = {**_new_refund(amount), **changes}
            refunds.append(made)
            if made["state"] == "succeeded":
                done = _sum(each for each in refunds if each["state"] == "succeeded")
                charge["state"] = "refunded" if done >= total else "partially_refunded"
            return made

        request = {"id": charge_id, "total": str(amount)}
        with self._lock:  # two threads can't refund the same money
            return dict(self._write(Operation.REFUND, account, idempotency_value, request, refund))

    def read_charge(
        self, operation: Operation, account: str, name: str, value: str
    ) -> ChargeAnswer | None:
        """The only charge of the account whose field ``name`` is ``value``."""
        ref = ProviderRef(value) if name == "id" else None
        with self._lock:
            self.operations.append(OperationRecord(operation=operation, provider_ref=ref))
            outcome = self._charge_outcome(operation)
            found = [charge for charge in self._charges[account] if charge[name] == value]
            if len(found) > 1:
                raise SeveralChargesError
            return self._answer(found[0], outcome.changes) if found else None

    def _write(
        self,
        operation: Operation,
        account: str,
        idempotency_value: str,
        request: Body,
        effect: Callable[[Mapping[str, str]], Body],
    ) -> Body:
        """Run ``effect`` once per idempotency value; if it raises, the value stays unused.

        A repeated value returns what it made as it is now, not as it was.
        """
        key, fingerprint = (account, operation, idempotency_value), _hash(request)
        charge_id, created = request.get("id"), False
        try:
            outcome = self._charge_outcome(operation)
            known = self._keys.get(key)
            if known is None:
                known = self._keys[key] = (fingerprint, effect(outcome.changes))
                created = operation is not Operation.CANCEL_CHARGE
            elif known[0] != fingerprint:
                raise KeyReusedError
            charge_id = charge_id or known[1]["id"]
            if outcome.lost is not None:
                raise outcome.lost
            return known[1]
        finally:
            self.operations.append(
                OperationRecord(
                    operation=operation,
                    idempotency_value=idempotency_value,
                    provider_ref=None if charge_id is None else ProviderRef(charge_id),
                    created=created,
                )
            )

    def _charge(self, account: str, charge_id: str) -> Body:
        for charge in self._charges[account]:
            if charge["id"] == charge_id:
                return charge
        raise NoChargeError

    def _answer(self, charge: Body, changes: Mapping[str, str] = _NOTHING) -> ChargeAnswer:
        refunds = tuple(dict(refund) for refund in self._refunds[charge["id"]])
        return ChargeAnswer({**charge, **changes}, refunds)

    def _charge_outcome(self, operation: Operation) -> ChargeOutcome:
        outcome = self.next_outcome(operation)
        return outcome if isinstance(outcome, ChargeOutcome) else ChargeOutcome()

    def _record(self, operation: Operation, ref: ProviderRef | None, created: bool) -> None:
        record = OperationRecord(operation=operation, provider_ref=ref, created=created)
        self.operations.append(record)

    def reset(self) -> None:
        """Forget everything: between tests."""
        self.operations.clear()
        self._scripts.clear()
        self._charges.clear()
        self._refunds.clear()
        self._keys.clear()
        self.pos.reset()


def _hash(request: Body) -> str:
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


def _number(text: str) -> Decimal:
    """Zero if a script made it invalid: the adapter already fails with that answer."""
    try:
        number = Decimal(text)
    except InvalidOperation:
        return Decimal(0)
    return number if number.is_finite() and number > 0 else Decimal(0)


def _sum(refunds: Iterable[Body]) -> Decimal:
    return sum((_number(refund["total"]) for refund in refunds), Decimal(0))


def _new_refund(amount: Decimal) -> Body:
    return {
        "id": f"fake-ref-{uuid4().hex}",
        "state": "succeeded",
        "total": str(amount),
        "internal_note": RAW_MARKER,
    }


def _new_charge(order: Body, expires_in: timedelta) -> Body:
    charge_id = f"fake-chg-{uuid4().hex}"
    return {
        "id": charge_id,
        "reference": order["reference"],
        "state": "pending",
        "total": order["total"],
        "currency": order["currency"],
        "expires": (datetime.now(UTC) + expires_in).isoformat(),
        "qr": f"fake-qr-{charge_id}" if order["method"] == "qr" else "",
        "internal_note": RAW_MARKER,
    }


world = FakeWorld()
