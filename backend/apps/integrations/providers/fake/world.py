"""``FakeWorld``: what the fake provider remembers and what it answers next (SPEC-03 design §3.9).

In memory, one per process and shared by every ``FakeAdapter``: the core builds an adapter per
operation. It never keeps credentials nor a whole request.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import Lock
from uuid import uuid4

from apps.integrations.engine import ConnectionStatus, Operation, ProviderRef

# A charge as the provider would send it: text, with names of its own.
type Body = dict[str, str]
BODY_FIELDS = frozenset(
    {"id", "reference", "state", "total", "currency", "expires", "qr", "internal_note"}
)

RAW_MARKER = "fake-raw-marker"  # in every body, in a field the contract doesn't have (AC-ENG-23)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChargeOutcome:
    """A charge operation that reaches the provider.

    ``changes`` replaces fields: in a read, of that answer; in a creation, of the charge it makes.
    If no charge is found or made (a repeated key makes none), they have no effect. ``lost`` is
    raised after creating: the charge exists but the answer never arrived (RN-ENG-11).
    """

    changes: Mapping[str, str] = field(default_factory=dict)
    lost: Exception | None = None


# What a scripted operation does: raise the exception, without any effect, or answer.
type Outcome = Exception | ConnectionStatus | ChargeOutcome


class KeyReusedError(Exception):
    """The idempotency value was already used with another order."""


class SeveralChargesError(Exception):
    """More than one charge of the account matches: none of them is the answer (Q-333)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationRecord:
    """One operation the fake received; ``created`` if it made something new at the provider."""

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
        self._keys: dict[tuple[str, str], tuple[str, Body]] = {}  # -> hash of the order, charge
        self._lock = Lock()

    def script(self, operation: Operation, outcome: Outcome) -> None:
        """Queue what a later call to ``operation`` does: in order, each outcome once.

        An outcome the operation can't have fails here: there it would look like a provider error.
        """
        expected = ConnectionStatus if operation is Operation.TEST_CONNECTION else ChargeOutcome
        if not isinstance(outcome, Exception | expected):
            raise TypeError(f"{operation.value}: must be an exception or a {expected.__name__}")
        if isinstance(outcome, ChargeOutcome):
            if outcome.lost is not None and not operation.mutating:
                raise TypeError(f"{operation.value}: a read has nothing to lose, script the error")
            if unknown := outcome.changes.keys() - BODY_FIELDS:
                raise TypeError(f"{operation.value}: not in a charge: {', '.join(sorted(unknown))}")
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
    ) -> Body:
        """The charge of that idempotency value, created if it is new (RN-ENG-06)."""
        fingerprint = _hash({**order, "expires_in": str(expires_in)})
        ref, created = None, False
        with self._lock:  # two threads with the same key make one charge
            try:
                outcome = self._charge_outcome(Operation.CREATE_CHARGE)
                known = self._keys.get((account, idempotency_value))
                if known is None:
                    charge = {**_new_charge(order, expires_in), **outcome.changes}
                    self._charges[account].append(charge)
                    self._keys[account, idempotency_value] = (fingerprint, charge)
                    created = True
                elif known[0] == fingerprint:
                    charge = known[1]
                else:
                    raise KeyReusedError
                ref = ProviderRef(charge["id"])
                if outcome.lost is not None:
                    raise outcome.lost
                return dict(charge)
            finally:
                self.operations.append(
                    OperationRecord(
                        operation=Operation.CREATE_CHARGE,
                        idempotency_value=idempotency_value,
                        provider_ref=ref,
                        created=created,
                    )
                )

    def read_charge(self, operation: Operation, account: str, name: str, value: str) -> Body | None:
        """The only charge of the account whose field ``name`` is ``value``."""
        ref = ProviderRef(value) if name == "id" else None
        self.operations.append(OperationRecord(operation=operation, provider_ref=ref))
        outcome = self._charge_outcome(operation)
        found = [charge for charge in self._charges[account] if charge[name] == value]
        if len(found) > 1:
            raise SeveralChargesError
        return {**found[0], **outcome.changes} if found else None

    def _charge_outcome(self, operation: Operation) -> ChargeOutcome:
        outcome = self.next_outcome(operation)
        return outcome if isinstance(outcome, ChargeOutcome) else ChargeOutcome()

    def reset(self) -> None:
        """Forget everything: between tests."""
        self.operations.clear()
        self._scripts.clear()
        self._charges.clear()
        self._keys.clear()


def _hash(order: Body) -> str:
    return hashlib.sha256(json.dumps(order, sort_keys=True).encode()).hexdigest()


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
