"""The ``branch_link`` section of the field data migration (RF-INT-16, Q-453 a), design.md §12.8).

Only ``services/migrate_field_data.py`` calls ``migrate_links``, under the tenant scope of one
organization and for one registered adapter, after that adapter's integrations: the same run, the
same counts and the same ``integration.field_data_migrated`` (its ``count`` is of sections, and a
link's ``data`` is one, design.md §12.5).

The links of the adapter's provider whose ``data`` is not in the adapter's version, in batches by id
(inactive ones too, as their integrations); each one in its own short transaction:

1. the link locked ``FOR NO KEY UPDATE`` (``bounded_lock_wait``), alone: no other lock is held, so
   no cycle with the integration → ``Branch`` → link order of the writers (design.md §4.6);
2. its version checked again under the lock: one a newer write or another run already left in the
   current version is skipped, nothing written;
3. ``current_section`` and one ``.update()`` of ``data`` and its version; ``updated_at`` does not
   change (it is not an edit).

A link that can't be carried is not written: it is logged as ``integrations.field_data_outdated``
(ERROR, ``operation=command``, its ``branch_link_id``, design.md §3.10) and counted by ``kind``. A
dry run reads without locks and writes nothing. No value nor field name reaches a log (C-06).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator

from django.db import transaction

from apps.common.logging import get_logger
from apps.common.tenancy.context import TenantContext
from apps.common.tenancy.locks import bounded_lock_wait
from apps.integrations.domain.field_data import FieldDataOutdated, current_section
from apps.integrations.engine import BaseAdapter, FieldSection
from apps.integrations.models import BranchLink

logger = get_logger(__name__)

OUTDATED_EVENT = "integrations.field_data_outdated"
SECTION = FieldSection.BRANCH_LINK

# What a link's section turned out as: ("migrated", from_version), ("skipped", 0) or (kind, 0).
Outcome = tuple[str, int]


def migrate_links(
    ctx: TenantContext, adapter_cls: type[BaseAdapter], batch_size: int, dry_run: bool
) -> Iterator[Outcome]:
    """One outcome per listed link, yielded once its transaction is over."""
    after: uuid.UUID | None = None
    while ids := pending_links(ctx, adapter_cls, after, batch_size):
        for link_id in ids:
            yield carry_link(ctx, adapter_cls, link_id, dry_run)
        after = ids[-1]


def pending_links(
    ctx: TenantContext, adapter_cls: type[BaseAdapter], after: uuid.UUID | None, limit: int
) -> list[uuid.UUID]:
    """The next ``limit`` links of the adapter's provider out of its version, by id."""
    code, version = adapter_cls.provider_code, adapter_cls.field_schema.version
    found = BranchLink.objects.for_tenant(ctx).filter(integration__provider_code=code)
    if after is not None:
        found = found.filter(pk__gt=after)
    outdated = found.exclude(field_schema_version=version).order_by("pk")
    return list(outdated.values_list("pk", flat=True)[:limit])


def carry_link(
    ctx: TenantContext, adapter_cls: type[BaseAdapter], link_id: uuid.UUID, dry_run: bool
) -> Outcome:
    to_version = adapter_cls.field_schema.version
    with transaction.atomic():
        link = _read(ctx, link_id, dry_run)
        if link is None or link.field_schema_version == to_version:
            return "skipped", 0
        stored_version = link.field_schema_version
        try:
            migrated = current_section(
                adapter_cls, SECTION, link.data, stored_version=stored_version
            )
        except FieldDataOutdated as error:
            logger.error(
                OUTDATED_EVENT,
                branch_link_id=str(link.pk),
                provider_code=adapter_cls.provider_code,
                section=SECTION.value,
                stored_version=stored_version,
                from_version=error.from_version,
                to_version=error.to_version,
                kind=error.kind,
                operation="command",
            )
            return error.kind, 0
        if not dry_run:
            rows = BranchLink.objects.for_tenant(ctx).filter(pk=link.pk)
            rows.update(data=migrated, field_schema_version=to_version)
    return "migrated", stored_version


def _read(ctx: TenantContext, link_id: uuid.UUID, dry_run: bool) -> BranchLink | None:
    """The link as stored now: under its lock, out of a dry run."""
    found = BranchLink.objects.for_tenant(ctx).filter(pk=link_id)
    if dry_run:
        return found.first()
    with bounded_lock_wait():
        return found.select_for_update(no_key=True).first()
