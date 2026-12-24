"""A link's data with a schema version (RN-INT-28, Q-453 a); design.md §12.2, §12.8; T-INT-61).

On the real database, with an adapter whose ``branch_link`` section is in version 2 (the step 1->2
renames its field): the representation of a link carries its data in the current shape and never
writes (AC-INT-47); a new link stores the current version (AC-INT-48); data that can't be carried
falls back to the fields the current schema declares, logged without values nor field names
(AC-INT-49); migration 0006 adds the column with ``db_default=1`` and its way back refuses while a
link is above version 1 (RNF-INT-06, C-17). Synthetic values.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Mapping
from importlib import import_module
from types import MappingProxyType
from typing import Any

import pytest
import structlog
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.operations import RunSQL
from django.test import Client
from django.test.utils import CaptureQueriesContext
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common import feature_flags
from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.current import tenant_scope
from apps.integrations.engine import (
    FieldMigration,
    FieldSchema,
    FieldSection,
    FieldSpec,
    FieldType,
    StoredValue,
)
from apps.integrations.models import BranchLink, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services.create_branch_link import create_branch_link
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import STEP_MESSAGE, raising_step
from tests.integrations.api.test_branch_links_read import get, member
from tests.integrations.services.test_field_schema_version import copy_without_version
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_resolve_context import new_integration as with_credentials
from tests.integrations.test_branch_link_constraints import insert, new_branch, new_integration
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

MIGRATION = import_module("apps.integrations.migrations.0006_branch_link_field_schema_version")
GUARD_MESSAGE = "integrations 0006: a link has field_schema_version above 1"
OUTDATED_EVENT = "integrations.field_data_outdated"
LINKS = "/api/branch-links/"

PLACE = "fake-place-7c1e"
OLD_NOTE = "fake-old-note-2b9d"
DATA_V1: Mapping[str, StoredValue] = MappingProxyType({"location": PLACE})
DATA_V2: Mapping[str, StoredValue] = MappingProxyType({"address": PLACE})
# Values and field names of version 1 that no log may repeat (C-06).
STORED = [PLACE, OLD_NOTE, "location", "address", STEP_MESSAGE]


def move_location(
    section: FieldSection, values: Mapping[str, StoredValue]
) -> dict[str, StoredValue]:
    """1 -> 2: ``location`` is now ``address``; the other sections do not change."""
    result = dict(values)
    if section is FieldSection.BRANCH_LINK and "location" in result:
        result["address"] = result.pop("location")
    return result


LINKS_SCHEMA = FieldSchema(
    credentials=FakeAdapter.field_schema.credentials,
    configuration=FakeAdapter.field_schema.configuration,
    branch_link=(FieldSpec("address", FieldType.STRING, "Dirección"),),
    version=2,
)


def links_adapter(code: str, step: FieldMigration) -> type[FakeAdapter]:
    return fake_adapter_class(
        provider_code=code,
        field_schema=LINKS_SCHEMA,
        field_migrations=MappingProxyType({1: step}),
    )


LINKS_ADAPTER = links_adapter("fake_links", move_location)
BROKEN_ADAPTER = links_adapter("fake_links_broken", raising_step)


@pytest.fixture(autouse=True)
def links_registered() -> Iterator[None]:
    with registry_override(LINKS_ADAPTER, BROKEN_ADAPTER):
        yield


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """The serializer logs: a logger cached here would escape ``capture_logs`` in later tests."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


def linked_in_v1(
    organization: Organization,
    code: str = LINKS_ADAPTER.provider_code,
    data: Mapping[str, StoredValue] = DATA_V1,
    **fields: Any,
) -> BranchLink:
    """A link of ``code`` whose data was written in version 1 (its integration is current)."""
    suffix = uuid.uuid4().hex[:6]
    integration = new_integration(organization, f"Cuenta {suffix}")
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        provider_code=code, field_schema_version=LINKS_SCHEMA.version
    )
    link = insert(new_branch(organization, f"Centro {suffix}"), integration, **fields)
    links(link).update(data=dict(data))
    return links(link).get()


def links(link: BranchLink) -> Any:
    return BranchLink.objects.unscoped(PLATFORM).filter(pk=link.pk)


def stored(link: BranchLink) -> tuple[Any, ...]:
    found = links(link).get()
    return (found.data, found.field_schema_version, found.updated_at)


def read(client: Client, organization: Organization, link: BranchLink) -> list[dict[str, Any]]:
    """The link as an owner gets it by id and in the listing."""
    owner = member(organization, Role.OWNER)
    one = get(client, owner, organization.id, f"{LINKS}{link.pk}/")
    listed = get(client, owner, organization.id, LINKS)
    assert (one.status_code, listed.status_code) == (200, 200)
    return [one.json(), *listed.json()["results"]]


def outdated(logs: list[Any]) -> list[Any]:
    return [log for log in logs if log["event"] == OUTDATED_EVENT]


def test_AC_INT_47_branch_link_data_read_in_current_shape(
    client: Client, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    link = linked_in_v1(organization)
    before = stored(link)

    with capture_logs() as logs:
        views = read(client, organization, link)

    assert [view["data"] for view in views] == [dict(DATA_V2), dict(DATA_V2)]
    assert stored(link) == before  # reading never writes: still version 1, same data and date
    assert before[1] == 1
    assert recorded.events == []
    assert outdated(logs) == []


def queries_to_list(client: Client, organization: Organization) -> int:
    owner = member(organization, Role.OWNER)
    with CaptureQueriesContext(connection) as queries:
        listed = get(client, owner, organization.id, LINKS)
    assert listed.status_code == 200
    assert all(view["data"] == dict(DATA_V2) for view in listed.json()["results"])
    return len(queries.captured_queries)


def test_AC_INT_47_branch_link_listing_reads_no_integration_per_link(client: Client) -> None:
    one, three = new_org("A"), new_org("B")
    linked_in_v1(one)
    for _ in range(3):
        linked_in_v1(three)

    # The provider code comes with each link (``select_related``): no query per link.
    assert queries_to_list(client, three) == queries_to_list(client, one)


def test_AC_INT_48_create_branch_link_stores_current_version(
    settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = LINKS_ADAPTER.provider_code
    monkeypatch.setitem(feature_flags.REGISTRY, provider_flag(code), "test only")
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag(code): True}
    organization = new_org("A")
    integration = with_credentials(organization)
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(provider_code=code)
    ctx = admin_of(organization)
    world.reset()

    with tenant_scope(ctx):
        link = create_branch_link(
            ctx,
            branch_id=new_branch(organization).pk,
            integration_id=integration.pk,
            store_mode="create",
            data=dict(DATA_V2),
        )
    world.reset()

    assert link.field_schema_version == LINKS_SCHEMA.version
    assert stored(link)[:2] == (dict(DATA_V2), LINKS_SCHEMA.version)


@pytest.mark.parametrize(
    ("code", "version", "kind", "versions"),
    [
        (BROKEN_ADAPTER.provider_code, 1, "step_failed", (1, 2)),
        (LINKS_ADAPTER.provider_code, 5, "newer_than_adapter", (5, 2)),
    ],
)
def test_AC_INT_49_branch_link_data_falls_back_to_declared(
    client: Client,
    recorded: RecordingSink,
    code: str,
    version: int,
    kind: str,
    versions: tuple[int, int],
) -> None:
    organization = new_org("A")
    link = linked_in_v1(organization, code, {"address": PLACE, "location": OLD_NOTE})
    links(link).update(field_schema_version=version)
    before = stored(link)

    with capture_logs() as logs:
        views = read(client, organization, link)

    # Only what the current schema declares non-secret, as stored; ``200`` all the same.
    assert [view["data"] for view in views] == [{"address": PLACE}, {"address": PLACE}]
    assert stored(link) == before
    assert recorded.events == []
    failures = outdated(logs)
    assert len(failures) == 2  # the detail and the listing
    assert {
        (
            log["log_level"],
            log["branch_link_id"],
            log["provider_code"],
            log["section"],
            log["stored_version"],
            (log["from_version"], log["to_version"]),
            log["kind"],
            log["operation"],
        )
        for log in failures
    } == {("error", str(link.pk), code, "branch_link", version, versions, kind, "read_detail")}
    assert all("integration_id" not in log for log in failures)
    assert [value for value in STORED if value in repr(logs)] == []


def test_AC_INT_47_branch_link_of_unregistered_provider_is_read_as_stored(
    client: Client, recorded: RecordingSink
) -> None:
    """Its provider left the registry: no schema to carry it with, so it comes back as stored."""
    organization = new_org("A")
    link = linked_in_v1(organization, "fake_links_gone", {"location": PLACE, "note": OLD_NOTE})
    before = stored(link)

    with capture_logs() as logs:
        views = read(client, organization, link)

    assert [view["data"] for view in views] == [{"location": PLACE, "note": OLD_NOTE}] * 2
    assert stored(link) == before
    assert recorded.events == []
    assert outdated(logs) == []


def test_RN_INT_28_branch_link_without_column_gets_version_one() -> None:
    link = linked_in_v1(new_org("A"))
    other_branch = new_branch(Organization.objects.unscoped(PLATFORM).get(pk=link.organization_id))

    copied = copy_without_version(BranchLink, link.pk, branch_id=other_branch.pk)

    assert BranchLink.objects.unscoped(PLATFORM).get(pk=copied).field_schema_version == 1


@pytest.mark.parametrize("version", [0, -1])
def test_RN_INT_28_branch_link_version_below_one_is_rejected(version: int) -> None:
    link = linked_in_v1(new_org("A"))

    with pytest.raises(IntegrityError) as raised, transaction.atomic():
        links(link).update(field_schema_version=version)

    assert "branch_link_field_schema_version_positive" in str(raised.value)
    assert links(link).get().field_schema_version == 1


def test_RNF_INT_06_reverse_0006_refuses_with_version_above_one() -> None:
    [*schema, guard] = MIGRATION.Migration.operations
    assert isinstance(guard, RunSQL)
    assert guard.sql == RunSQL.noop  # the way forward copies nor changes any data
    assert [type(operation).__name__ for operation in schema] == ["AddField", "AddConstraint"]
    link = linked_in_v1(new_org("A"))

    # Everything in version 1: the guard lets the way back pass.
    assert isinstance(guard.reverse_sql, str)
    with connection.cursor() as cursor:
        cursor.execute(guard.reverse_sql)

    with transaction.atomic():
        links(link).update(field_schema_version=2)
        executor = MigrationExecutor(connection)
        with pytest.raises(DatabaseError) as raised, transaction.atomic():
            executor.migrate([("integrations", "0005_field_schema_version")])
        assert GUARD_MESSAGE in str(raised.value)
        links(link).update(field_schema_version=1)
    # Refused before any schema change: the column is still there.
    assert links(link).get().field_schema_version == 1
