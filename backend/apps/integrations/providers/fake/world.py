"""``FakeWorld``: what the fake provider remembers and what it answers next (SPEC-03 design §3.9).

In memory, one per process and shared by every ``FakeAdapter``: the core builds an adapter per
operation. It never keeps credentials nor a whole request.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass

from apps.integrations.engine import ConnectionStatus, Operation, ProviderRef

# What a scripted operation does: raise the exception or answer with the result.
type Outcome = Exception | ConnectionStatus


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

    def script(self, operation: Operation, outcome: Outcome) -> None:
        """Queue what a later call to ``operation`` does: in order, each outcome once."""
        self._scripts[operation].append(outcome)

    def next_outcome(self, operation: Operation) -> ConnectionStatus | None:
        """Raise or return the next scripted outcome; ``None`` if there is none."""
        try:
            outcome = self._scripts[operation].popleft()
        except IndexError:
            return None
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def reset(self) -> None:
        """Forget everything: between tests."""
        self.operations.clear()
        self._scripts.clear()


world = FakeWorld()
