"""What is left of the field data migration: ``--check`` of the command (RF-INT-16, design §12.5).

Only ``manage.py integrations_migrate_field_data --check`` calls this (T-INT-60); it reads and
writes nothing, takes no lock and emits no event, so it runs without ``--operator`` (as the
re-encryption's ``--check``, ADR-0003 §5.4). Organizations are listed with
``unscoped(PLATFORM_COMMAND)`` (only their ids) and each one is read under
``tenant_scope(system_context(org, PLATFORM_COMMAND))``, suspended ones and inactive or
disconnected integrations too, as the run walks them.

Per registered provider (or the one of ``provider_code``), every stored section is put through
``current_section``, whatever its version: the migration is not done while one is in an earlier
version (``outdated``), one is refused (``failing``: a step that raises or a result that does not
validate, also at the current version) or one is newer than the adapter (``newer``, a gradual
deploy or a rollback, Q-454 a)). A section in an earlier version that is also refused counts in
both. A link's ``data`` is a section of its integration's provider (design.md §12.8). Each refused
section is logged as ``integrations.field_data_outdated`` (ERROR, ``operation=command``) with its
``integration_id``, or ``branch_link_id`` for a link: ids go to the log, never to the output.
Integrations of a provider out of the registry are counted apart (``unregistered``) and are not
pending: there is nothing to migrate them to (Q-422 a)). No value nor field name is read into a
log or an exception (C-06); no secret is read.
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from django.db.models import Count

from apps.common.logging import get_logger
from apps.common.tenancy.context import SystemReason, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.locks import system_context
from apps.common.tenancy.querysets import UnscopedReason
from apps.integrations.domain.field_data import FieldDataOutdated, current_section
from apps.integrations.engine import BaseAdapter, FieldSection, StoredValue, get_registry
from apps.integrations.models import BranchLink, CredentialSet, Integration
from apps.tenancy.models import Organization

logger = get_logger(__name__)

OUTDATED_EVENT = "integrations.field_data_outdated"
NEWER = "newer_than_adapter"


@dataclass(frozen=True, slots=True)
class ProviderCheck:
    """Sections left of one provider; ``version`` is ``None`` for one out of the registry."""

    provider_code: str
    version: int | None
    outdated: int
    failing: int
    newer: int
    unregistered: int  # integrations

    @property
    def left(self) -> int:
        return self.outdated + self.failing + self.newer


def check_field_data(
    *, provider_code: str | None = None, chunk_size: int = 100
) -> tuple[ProviderCheck, ...]:
    registry = get_registry()
    registered = registry.codes()
    codes = sorted(registered if provider_code is None else registered & {provider_code})
    counts: dict[str, Counter[str]] = {}
    for organization_id in _organization_ids():
        ctx = system_context(organization_id, SystemReason.PLATFORM_COMMAND)
        with tenant_scope(ctx):
            _count_unregistered(ctx, registered, provider_code, counts)
            for code in codes:
                adapter_cls = registry.get(code)
                for stored in _sections(ctx, code, chunk_size):
                    # a provider is listed once it has a stored section, even a current one
                    counts.setdefault(code, Counter()).update(_state(adapter_cls, *stored))
    return tuple(
        ProviderCheck(
            code,
            registry.get(code).field_schema.version if code in registered else None,
            tally["outdated"],
            tally["failing"],
            tally["newer"],
            tally["unregistered"],
        )
        for code, tally in sorted(counts.items())
    )


def _organization_ids() -> Iterable[uuid.UUID]:
    organizations = Organization.objects.unscoped(UnscopedReason.PLATFORM_COMMAND)
    return list(organizations.order_by("pk").values_list("pk", flat=True))


def _count_unregistered(
    ctx: TenantContext,
    registered: frozenset[str],
    provider_code: str | None,
    counts: dict[str, Counter[str]],
) -> None:
    integrations = Integration.objects.for_tenant(ctx).exclude(provider_code__in=registered)
    if provider_code is not None:
        integrations = integrations.filter(provider_code=provider_code)
    for found in integrations.values("provider_code").annotate(rows=Count("pk")).order_by():
        counts.setdefault(found["provider_code"], Counter())["unregistered"] += found["rows"]


_Section = tuple[FieldSection, uuid.UUID, Mapping[str, StoredValue], int, frozenset[str]]


def _sections(ctx: TenantContext, code: str, chunk_size: int) -> Iterable[_Section]:
    """Every stored section of ``code`` in the organization: configurations, sets, then links."""
    integrations = Integration.objects.for_tenant(ctx).filter(provider_code=code).order_by("pk")
    for pk, configuration, version in integrations.values_list(
        "pk", "configuration", "field_schema_version"
    ).iterator(chunk_size=chunk_size):
        yield FieldSection.CONFIGURATION, pk, configuration, version, frozenset()
    sets = CredentialSet.objects.for_tenant(ctx).filter(integration__provider_code=code)
    columns = ("integration_id", "public_fields", "field_schema_version", "secret_field_names")
    for integration_id, public_fields, version, secrets in (
        sets.order_by("integration_id").values_list(*columns).iterator(chunk_size=chunk_size)
    ):
        yield FieldSection.CREDENTIALS, integration_id, public_fields, version, frozenset(secrets)
    found = BranchLink.objects.for_tenant(ctx).filter(integration__provider_code=code)
    for link_id, data, version in (
        found.order_by("pk")
        .values_list("pk", "data", "field_schema_version")
        .iterator(chunk_size=chunk_size)
    ):
        yield FieldSection.BRANCH_LINK, link_id, data, version, frozenset()


def _state(
    adapter_cls: type[BaseAdapter],
    section: FieldSection,
    owner_id: uuid.UUID,
    values: Mapping[str, StoredValue],
    stored_version: int,
    secret_names: frozenset[str],
) -> Iterable[str]:
    """What one section adds to its provider's counts (none when it is current and valid)."""
    states = ["outdated"] if stored_version < adapter_cls.field_schema.version else []
    try:
        current_section(
            adapter_cls, section, values, stored_version=stored_version, secret_names=secret_names
        )
    except FieldDataOutdated as error:
        owner = "branch_link_id" if section is FieldSection.BRANCH_LINK else "integration_id"
        logger.error(
            OUTDATED_EVENT,
            **{owner: str(owner_id)},
            provider_code=adapter_cls.provider_code,
            section=section.value,
            stored_version=stored_version,
            from_version=error.from_version,
            to_version=error.to_version,
            kind=error.kind,
            operation="command",
        )
        states.append("newer" if error.kind == NEWER else "failing")
    return states
