"""Persist the stored field data in the current schema version (RF-INT-16, AC-INT-50, §12.5).

Only ``manage.py integrations_migrate_field_data`` calls this (T-INT-60), which validates the
operator and turns ``MigrationReport.failed`` into its exit code. Reads already migrate in memory
(T-INT-58); this writes what nobody edited, so a later schema version does not have to carry it.

``migrate_field_data(operator, ...)`` lists the organizations with ``unscoped(PLATFORM_COMMAND)``
(only their ids) and works on each under ``tenant_scope(system_context(org, PLATFORM_COMMAND))``,
suspended ones and inactive or disconnected integrations too (Q-427). Per registered provider (or
the one of ``provider_code``), the integrations whose ``configuration`` or set is not in the
adapter's version, in batches by id; each one in its own short transaction:

1. the integration locked (``lock_integration``), then its set ``FOR UPDATE``: the order of a
   replacement, so neither waits for the other in a cycle;
2. each section listed as outdated is checked again under the lock: one an edit, a replacement or
   another run already left in the current version is skipped, nothing written;
3. ``current_section`` (``domain/field_data.py``), and one ``.update()`` of the section and its
   version. ``updated_at``, ``credentials_updated_at``, the set's ``version``, ``ciphertext`` and
   ``key_id`` do not change: it is not an edit nor a replacement. No secret is read.

Then the provider's links, each one under its own lock (``services/migrate_branch_link_data.py``,
design.md §12.8): their ``data`` is one more section of the same counts and event.

A section that can't be migrated is not written (the other one of its row still is): it is
counted by ``kind`` and logged as ``integrations.field_data_outdated`` (ERROR,
``operation=command``), and the run goes on, so it stays pending and the run is idempotent. A
provider out of the registry has nothing to migrate to: its integrations are counted as
``unregistered``, not as failures (Q-422 a)).

Per organization and provider that migrated a section, one ``integration.field_data_migrated``
(``provider_code``, ``count`` of sections, ``from_versions``, ``to_version``, ``os_user``; actor
the operator), in its own transaction after its rows, as ``services/reencrypt.py`` (ADR-0003 §6).
A run cut in the middle still emits it for what it committed and re-raises the original error;
an event that can't be emitted is logged as ``integrations.field_data_audit_failed`` (counts only)
and its error raised. ``dry_run`` walks the same rows without locks, writes nor events. Per
provider, at the end, ``integrations.field_data_migrated_batch`` (design.md §3.10). No value nor
field name reaches an event, a log nor an exception (C-06).
"""

from __future__ import annotations

import time
import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from django.db import transaction
from django.db.models import Count

from apps.common.audit.port import AuditActor
from apps.common.logging import get_logger
from apps.common.tenancy.context import SystemReason, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.locks import bounded_lock_wait, system_context
from apps.common.tenancy.querysets import UnscopedReason
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.field_data import FieldDataOutdated, current_section
from apps.integrations.engine import BaseAdapter, FieldSection, get_registry
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.selectors.integrations import lock_integration
from apps.integrations.services.audit import audit_trigger, record_event
from apps.integrations.services.migrate_branch_link_data import migrate_links
from apps.tenancy.models import Organization
from apps.tenancy.services.platform_org import Operator

logger = get_logger(__name__)

OUTDATED_EVENT = "integrations.field_data_outdated"
AUDIT_FAILED_EVENT = "integrations.field_data_audit_failed"
BATCH_EVENT = "integrations.field_data_migrated_batch"
DEFAULT_BATCH_SIZE = 100
MIGRATED = IntegrationsAuditAction.INTEGRATION_FIELD_DATA_MIGRATED


@dataclass(frozen=True, slots=True)
class ProviderReport:
    """Counts of one provider; ``to_version`` is ``None`` for one out of the registry."""

    provider_code: str
    to_version: int | None
    migrated: int
    skipped: int
    failed: Mapping[str, int]  # sections by ``kind``
    unregistered: int  # integrations


@dataclass(frozen=True, slots=True)
class MigrationReport:
    """What a run did, by provider: counts only (no organization, row nor value)."""

    providers: tuple[ProviderReport, ...]
    dry_run: bool

    @property
    def migrated(self) -> int:
        return sum(each.migrated for each in self.providers)

    @property
    def skipped(self) -> int:
        return sum(each.skipped for each in self.providers)

    @property
    def failed(self) -> int:
        return sum(sum(each.failed.values()) for each in self.providers)

    @property
    def unregistered(self) -> int:
        return sum(each.unregistered for each in self.providers)


@dataclass(slots=True)
class _Tally:
    migrated: int = 0
    skipped: int = 0
    failed: Counter[str] = field(default_factory=Counter)
    unregistered: int = 0
    from_versions: set[int] = field(default_factory=set)

    def add(self, other: _Tally) -> None:
        self.migrated += other.migrated
        self.skipped += other.skipped
        self.failed.update(other.failed)
        self.unregistered += other.unregistered
        self.from_versions |= other.from_versions


@dataclass(frozen=True, slots=True)
class _Pending:
    """An integration listed with at least one section out of the current version."""

    integration_id: uuid.UUID
    configuration: bool
    credentials: bool


# What a section turned out as: ("migrated", from_version), ("skipped", 0) or (kind, 0).
_Outcome = tuple[str, int]


@audit_trigger(MIGRATED)
def migrate_field_data(
    operator: Operator,
    *,
    provider_code: str | None = None,
    batch_size: int = DEFAULT_BATCH_SIZE,
    dry_run: bool = False,
) -> MigrationReport:
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError("batch_size must be a positive integer")
    started = time.perf_counter()
    registry = get_registry()
    registered = registry.codes()
    codes = sorted(registered if provider_code is None else registered & {provider_code})
    totals: dict[str, _Tally] = {}
    for organization_id in _organization_ids():
        ctx = system_context(organization_id, SystemReason.PLATFORM_COMMAND)
        with tenant_scope(ctx):
            _count_unregistered(ctx, registered, provider_code, totals)
            for code in codes:
                done = _Tally()
                _migrate_provider(ctx, operator, registry.get(code), batch_size, dry_run, done)
                totals.setdefault(code, _Tally()).add(done)
    return _report(totals, registered, dry_run, started)


def _organization_ids() -> Iterable[uuid.UUID]:
    organizations = Organization.objects.unscoped(UnscopedReason.PLATFORM_COMMAND)
    return list(organizations.order_by("pk").values_list("pk", flat=True))


def _count_unregistered(
    ctx: TenantContext,
    registered: frozenset[str],
    provider_code: str | None,
    totals: dict[str, _Tally],
) -> None:
    integrations = Integration.objects.for_tenant(ctx).exclude(provider_code__in=registered)
    if provider_code is not None:
        integrations = integrations.filter(provider_code=provider_code)
    for found in integrations.values("provider_code").annotate(rows=Count("pk")).order_by():
        totals.setdefault(found["provider_code"], _Tally()).unregistered += found["rows"]


def _migrate_provider(
    ctx: TenantContext,
    operator: Operator,
    adapter_cls: type[BaseAdapter],
    batch_size: int,
    dry_run: bool,
    done: _Tally,
) -> None:
    """Adds to ``done`` row by row, so an interrupted run still audits what it committed."""
    try:
        after: uuid.UUID | None = None
        while rows := _pending(ctx, adapter_cls, after, batch_size):
            for pending in rows:
                for outcome, version in _carry_row(ctx, adapter_cls, pending, dry_run):
                    _count(done, outcome, version)
            after = rows[-1].integration_id
        for outcome, version in migrate_links(ctx, adapter_cls, batch_size, dry_run):
            _count(done, outcome, version)
    except BaseException:
        if not dry_run and done.migrated:
            _record_interrupted(ctx, operator, adapter_cls, done)
        raise
    if not dry_run and done.migrated:
        _record(ctx, operator, adapter_cls, done)


def _pending(
    ctx: TenantContext, adapter_cls: type[BaseAdapter], after: uuid.UUID | None, limit: int
) -> list[_Pending]:
    """The next ``limit`` integrations with a section out of the current version, by id."""
    code, version = adapter_cls.provider_code, adapter_cls.field_schema.version
    configurations = Integration.objects.for_tenant(ctx).filter(provider_code=code)
    sets = CredentialSet.objects.for_tenant(ctx).filter(integration__provider_code=code)
    if after is not None:
        configurations = configurations.filter(pk__gt=after)
        sets = sets.filter(integration_id__gt=after)
    outdated_configurations = configurations.exclude(field_schema_version=version).order_by("pk")
    outdated_sets = sets.exclude(field_schema_version=version).order_by("integration_id")
    by_configuration = set(outdated_configurations.values_list("pk", flat=True)[:limit])
    by_set = set(outdated_sets.values_list("integration_id", flat=True)[:limit])
    ids = sorted(by_configuration | by_set)[:limit]
    return [_Pending(each, each in by_configuration, each in by_set) for each in ids]


def _carry_row(
    ctx: TenantContext, adapter_cls: type[BaseAdapter], pending: _Pending, dry_run: bool
) -> list[_Outcome]:
    """The listed sections of one integration; a dry run reads without locks and writes nothing."""
    outcomes: list[_Outcome] = []
    with transaction.atomic():
        if dry_run:
            integration = Integration.objects.for_tenant(ctx).get(pk=pending.integration_id)
        else:
            integration = lock_integration(ctx, pending.integration_id)
        if pending.configuration:
            outcomes.append(_carry(ctx, adapter_cls, integration, integration, dry_run))
        credential_set = _set_of(ctx, integration.pk, dry_run) if pending.credentials else None
        if credential_set is not None:
            outcomes.append(_carry(ctx, adapter_cls, integration, credential_set, dry_run))
    return outcomes


def _set_of(ctx: TenantContext, integration_id: uuid.UUID, dry_run: bool) -> CredentialSet | None:
    sets = CredentialSet.objects.for_tenant(ctx).filter(integration_id=integration_id)
    if dry_run:
        return sets.first()
    with bounded_lock_wait():  # after the integration's lock, as a replacement takes them
        return sets.select_for_update().first()


def _carry(
    ctx: TenantContext,
    adapter_cls: type[BaseAdapter],
    integration: Integration,
    holder: Integration | CredentialSet,
    dry_run: bool,
) -> _Outcome:
    """One section of ``holder``, as read (under its lock, out of a dry run), to the current one."""
    to_version = adapter_cls.field_schema.version
    stored_version = holder.field_schema_version
    if stored_version == to_version:  # an edit, a replacement or another run got there first
        return "skipped", 0
    if isinstance(holder, CredentialSet):
        section, values = FieldSection.CREDENTIALS, holder.public_fields
        secret_names = frozenset(holder.secret_field_names)
    else:
        section, values, secret_names = (
            FieldSection.CONFIGURATION,
            holder.configuration,
            frozenset(),
        )
    try:
        migrated = current_section(
            adapter_cls, section, values, stored_version=stored_version, secret_names=secret_names
        )
    except FieldDataOutdated as error:
        logger.error(
            OUTDATED_EVENT,
            integration_id=str(integration.pk),
            provider_code=adapter_cls.provider_code,
            section=section.value,
            stored_version=stored_version,
            from_version=error.from_version,
            to_version=error.to_version,
            kind=error.kind,
            operation="command",
        )
        return error.kind, 0
    if dry_run:
        return "migrated", stored_version
    if isinstance(holder, CredentialSet):
        sets = CredentialSet.objects.for_tenant(ctx).filter(pk=holder.pk)
        sets.update(public_fields=migrated, field_schema_version=to_version)
    else:
        integrations = Integration.objects.for_tenant(ctx).filter(pk=holder.pk)
        integrations.update(configuration=migrated, field_schema_version=to_version)
    return "migrated", stored_version


def _count(done: _Tally, outcome: str, version: int) -> None:
    if outcome == "migrated":
        done.migrated += 1
        done.from_versions.add(version)
    elif outcome == "skipped":
        done.skipped += 1
    else:
        done.failed[outcome] += 1


def _record_interrupted(
    ctx: TenantContext, operator: Operator, adapter_cls: type[BaseAdapter], done: _Tally
) -> None:
    """The event of the rows an interrupted run already committed; it never hides the error."""
    try:
        _record(ctx, operator, adapter_cls, done)
    except Exception:  # already logged by ``_record``; the original error is the one raised
        return


def _record(
    ctx: TenantContext, operator: Operator, adapter_cls: type[BaseAdapter], done: _Tally
) -> None:
    code = adapter_cls.provider_code
    try:
        with transaction.atomic():
            record_event(
                MIGRATED,
                ctx=ctx,
                actor=AuditActor.platform_operator(operator.email),
                metadata={
                    "provider_code": code,
                    "count": done.migrated,
                    "from_versions": sorted(done.from_versions),
                    "to_version": adapter_cls.field_schema.version,
                    "os_user": operator.os_user,
                },
            )
    except Exception:
        logger.error(AUDIT_FAILED_EVENT, rows=done.migrated, provider_code=code)
        raise


def _report(
    totals: dict[str, _Tally], registered: frozenset[str], dry_run: bool, started: float
) -> MigrationReport:
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    registry = get_registry()
    providers = []
    for code, tally in sorted(totals.items()):
        version = registry.get(code).field_schema.version if code in registered else None
        providers.append(
            ProviderReport(
                code,
                version,
                tally.migrated,
                tally.skipped,
                dict(tally.failed),
                tally.unregistered,
            )
        )
        logger.info(
            BATCH_EVENT,
            provider_code=code,
            to_version=version,
            rows=tally.migrated,
            skipped=tally.skipped,
            failed=sum(tally.failed.values()),
            unregistered=tally.unregistered,
            dry_run=dry_run,
            duration_ms=duration_ms,
        )
    return MigrationReport(tuple(providers), dry_run)
