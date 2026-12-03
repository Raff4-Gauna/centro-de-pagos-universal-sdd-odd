"""Re-encrypt the stored credential sets with the active key (RF-INT-15, AC-INT-44, ADR-0003 §5).

Step 3 of the rotation of ADR-0003 §5: ``K2`` is already the active key and every process still
reads ``K1``. Only ``manage.py integrations_reencrypt_credentials`` calls this (T-INT-15), which
validates the operator as SPEC-02's commands do and turns ``ReencryptResult.failed`` into its exit
code; ``pending_by_key`` serves its ``--check`` and ``--dry-run``.

``reencrypt_credentials(operator, batch_size=...)`` lists the organizations with
``unscoped(PLATFORM_COMMAND)`` (there is no tenant yet) and works on each under
``tenant_scope(system_context(org, PLATFORM_COMMAND))``: the operator is no member, so there is no
``UserActor``. A suspended organization is re-encrypted too, or its old key could never leave the
keyring. Per organization, the sets whose ``key_id`` is not the active one, in batches by id; each
set in its own short transaction (ADR-0003 §5.3):

1. its row locked ``FOR UPDATE`` (``bounded_lock_wait``);
2. ``key_id`` checked again under the lock: a set a replacement or another run already moved to
   the active key in between (or one deleted by a disconnection) is skipped, nothing written;
3. decrypted with the key of its row, sealed with the active key and a fresh nonce, and one
   ``UPDATE`` of ``ciphertext`` + ``key_id`` + ``reencrypted_at``. A concurrent resolution sees the
   old set whole or the new one whole (RN-INT-06). ``credentials_updated_at`` and ``version`` do not
   change (it is not a replacement) and no provider is called.

A set that does not decrypt (its key is not in the keyring, or a bad tag) is not written: it is
counted, logged as ``integrations.reencrypt_failed`` with ``integration_id`` and ``cipher_key_id``
only, and the run goes on. It stays pending, so the run is idempotent and can be cut and resumed.

Per organization that re-encrypted at least one set, one ``integration.credentials_reencrypted``
(``count``, ``from_key_ids``, ``to_key_id`` and ``os_user``; actor the operator, ADR-0003 §6,
design.md §6.4), in its own transaction after its sets: failed and skipped sets are not counted.
A run cut in the middle of an organization (a lock timeout, another database error, an interrupt)
still emits it for the sets already committed, in its own transaction, and re-raises the original
error; if that event cannot be emitted either, ``integrations.reencrypt_audit_failed`` (counts
only) is logged and the original error is the one raised (C-08, ADR-0003 §6).
Per batch, the log ``integrations.reencrypt_batch`` (design.md §3.10). No value, ciphertext, nonce
nor key reaches an event, a log, an exception or a ``repr`` (C-06, C-16).
"""

from __future__ import annotations

import time
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.common.audit.port import AuditActor
from apps.common.logging import get_logger
from apps.common.tenancy.context import SystemReason, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.locks import bounded_lock_wait, system_context
from apps.common.tenancy.querysets import UnscopedReason
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.credential_cipher import (
    CredentialCipherError,
    Sealed,
    open_sealed,
    seal,
)
from apps.integrations.keyring import Keyring, get_keyring
from apps.integrations.models import CredentialSet
from apps.integrations.services.audit import audit_trigger, record_event
from apps.tenancy.models import Organization
from apps.tenancy.services.platform_org import Operator

logger = get_logger(__name__)

BATCH_EVENT = "integrations.reencrypt_batch"
FAILED_EVENT = "integrations.reencrypt_failed"
AUDIT_FAILED_EVENT = "integrations.reencrypt_audit_failed"
DEFAULT_BATCH_SIZE = 100
_REENCRYPT_FIELDS = ["ciphertext", "key_id", "reencrypted_at"]


class _Outcome(Enum):
    REENCRYPTED = "reencrypted"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ReencryptResult:
    """Counters and key ids of a run (no organization, set nor value)."""

    reencrypted: int
    skipped: int
    failed: int
    from_key_ids: tuple[str, ...]
    to_key_id: str


@dataclass(slots=True)
class _Tally:
    reencrypted: int = 0
    skipped: int = 0
    failed: int = 0
    from_key_ids: set[str] = field(default_factory=set)

    def count(self, outcome: _Outcome, from_key_id: str) -> None:
        if outcome is _Outcome.REENCRYPTED:
            self.reencrypted += 1
            self.from_key_ids.add(from_key_id)
        elif outcome is _Outcome.SKIPPED:
            self.skipped += 1
        else:
            self.failed += 1

    def add(self, other: _Tally) -> None:
        self.reencrypted += other.reencrypted
        self.skipped += other.skipped
        self.failed += other.failed
        self.from_key_ids |= other.from_key_ids


@audit_trigger(IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REENCRYPTED)
def reencrypt_credentials(
    operator: Operator, *, batch_size: int = DEFAULT_BATCH_SIZE
) -> ReencryptResult:
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer")
    keyring = get_keyring()
    total = _Tally()
    for organization_id in _organization_ids():
        ctx = system_context(organization_id, SystemReason.PLATFORM_COMMAND)
        done = _Tally()
        with tenant_scope(ctx):
            try:
                _reencrypt_organization(ctx, keyring, batch_size, done)
            except BaseException:
                _record_interrupted(ctx, operator, done, keyring.active_id)
                raise
            if done.reencrypted:
                _record_organization(ctx, operator, done, keyring.active_id)
        total.add(done)
    return ReencryptResult(
        reencrypted=total.reencrypted,
        skipped=total.skipped,
        failed=total.failed,
        from_key_ids=tuple(sorted(total.from_key_ids)),
        to_key_id=keyring.active_id,
    )


def pending_by_key() -> dict[str, int]:
    """How many sets each key other than the active one still seals (``--check``, ``--dry-run``)."""
    active_id = get_keyring().active_id
    pending: Counter[str] = Counter()
    for organization_id in _organization_ids():
        ctx = system_context(organization_id, SystemReason.PLATFORM_COMMAND)
        with tenant_scope(ctx):
            sets = CredentialSet.objects.for_tenant(ctx).exclude(key_id=active_id)
            for row in sets.values("key_id").annotate(sets=Count("pk")).order_by():
                pending[row["key_id"]] += row["sets"]
    return dict(sorted(pending.items()))


def _organization_ids() -> Iterable[uuid.UUID]:
    organizations = Organization.objects.unscoped(UnscopedReason.PLATFORM_COMMAND)
    return list(organizations.order_by("pk").values_list("pk", flat=True))


def _pending_ids(
    ctx: TenantContext, active_id: str, after: uuid.UUID | None, limit: int
) -> list[uuid.UUID]:
    """The next batch of sets off the active key, by id: a failed one does not stall the run."""
    sets = CredentialSet.objects.for_tenant(ctx).exclude(key_id=active_id)
    if after is not None:
        sets = sets.filter(pk__gt=after)
    return list(sets.order_by("pk").values_list("pk", flat=True)[:limit])


def _reencrypt_organization(
    ctx: TenantContext, keyring: Keyring, batch_size: int, done: _Tally
) -> None:
    """Adds to ``done`` set by set, so an interrupted run still knows what it committed."""
    after: uuid.UUID | None = None
    while ids := _pending_ids(ctx, keyring.active_id, after, batch_size):
        started = time.perf_counter()
        batch = _Tally()
        for set_id in ids:
            outcome, from_key_id = _reencrypt_one(ctx, keyring, set_id)
            for tally in (batch, done):
                tally.count(outcome, from_key_id)
        logger.info(
            BATCH_EVENT,
            rows=batch.reencrypted,
            skipped=batch.skipped,
            failed=batch.failed,
            from_key_ids=sorted(batch.from_key_ids),
            to_key_id=keyring.active_id,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
        )
        after = ids[-1]


def _reencrypt_one(ctx: TenantContext, keyring: Keyring, set_id: uuid.UUID) -> tuple[_Outcome, str]:
    with transaction.atomic():
        with bounded_lock_wait():
            sets = CredentialSet.objects.for_tenant(ctx).select_for_update()
            row = sets.filter(pk=set_id).first()
        if row is None or row.key_id == keyring.active_id:
            return _Outcome.SKIPPED, ""
        from_key_id = row.key_id
        old = Sealed(
            key_id=from_key_id, format_version=row.format_version, blob=bytes(row.ciphertext)
        )
        secrets = _open(keyring, row, old)
        if secrets is None:
            logger.warning(
                FAILED_EVENT, integration_id=str(row.integration_id), cipher_key_id=from_key_id
            )
            return _Outcome.FAILED, from_key_id
        new = seal(keyring, ctx.organization_id, row.integration_id, secrets)
        row.ciphertext = new.blob
        row.key_id = new.key_id
        row.reencrypted_at = timezone.now()
        row.save(update_fields=_REENCRYPT_FIELDS)
    return _Outcome.REENCRYPTED, from_key_id


def _open(keyring: Keyring, row: CredentialSet, sealed: Sealed) -> dict[str, str] | None:
    """The secret fields, or ``None`` when they do not decrypt (the error says nothing more)."""
    try:
        return open_sealed(keyring, row.organization_id, row.integration_id, sealed)
    except CredentialCipherError:
        return None


def _record_interrupted(
    ctx: TenantContext, operator: Operator, done: _Tally, to_key_id: str
) -> None:
    """The event of the sets an interrupted run already committed; it never hides the error."""
    if not done.reencrypted:
        return
    try:
        _record_organization(ctx, operator, done, to_key_id)
    except Exception:
        logger.error(AUDIT_FAILED_EVENT, rows=done.reencrypted, to_key_id=to_key_id)


def _record_organization(
    ctx: TenantContext, operator: Operator, done: _Tally, to_key_id: str
) -> None:
    with transaction.atomic():
        record_event(
            IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REENCRYPTED,
            ctx=ctx,
            actor=AuditActor.platform_operator(operator.email),
            metadata={
                "count": done.reencrypted,
                "from_key_ids": sorted(done.from_key_ids),
                "to_key_id": to_key_id,
                "os_user": operator.os_user,
            },
        )
