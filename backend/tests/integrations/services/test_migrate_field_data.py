"""Persist the migration of the stored field data (``services/migrate_field_data.py``; T-INT-59).

AC-INT-50 on the real database (RF-INT-16, design.md §12.5): with the adapter of
``tests/fakes/field_migrations.py`` in version 3, every section of A and B written in version 1
(a disconnected integration and a suspended organization too) ends in version 3 with the migrated
values; secrets, key, dates and the set's version do not change; one
``integration.field_data_migrated`` per organization and provider, without values; a second run
changes nothing; a failing row is not written, is counted and logged; a section already current
under its lock is skipped; a concurrent ``PATCH`` keeps its configuration. Synthetic values.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterator
from types import MappingProxyType
from typing import Any

import pytest
import structlog
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common import feature_flags
from apps.common.audit.port import AuditActor, get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services import migrate_field_data as service
from apps.integrations.services import update_integration as update_service
from apps.integrations.services.migrate_field_data import migrate_field_data
from apps.tenancy.models import Organization
from apps.tenancy.services.platform_org import Operator
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import (
    CONFIGURATION_V1,
    CONFIGURATION_V3,
    CREDENTIALS_V1,
    CREDENTIALS_V3,
    MIGRATED_ADAPTER,
    MIGRATED_SCHEMA,
    MIGRATIONS,
    RAISING_ADAPTER,
    STEP_MESSAGE,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.integrations.services.test_replace_concurrency import wait_for_a_blocked_backend
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

MIGRATED = IntegrationsAuditAction.INTEGRATION_FIELD_DATA_MIGRATED
OPERATOR = Operator(email="operator@hub.test", os_user="ops")
CODE = MIGRATED_ADAPTER.provider_code
OTHER = fake_adapter_class(
    provider_code="fake_migrated_two",
    field_schema=MIGRATED_SCHEMA,
    field_migrations=MappingProxyType(dict(MIGRATIONS)),
)
# Values and field names of version 1 that no event nor log may repeat (C-06).
STORED = ["fake label", "fake-acct", "statement_label", "account_name", "statement_text"]
PATIENCE = 20.0


@pytest.fixture(autouse=True)
def migrated_registered(
    settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """The adapters in version 3, registered and enabled (the command does not look at flags)."""
    monkeypatch.setitem(feature_flags.REGISTRY, provider_flag(CODE), "test only")
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag(CODE): True}
    with registry_override(MIGRATED_ADAPTER, OTHER, RAISING_ADAPTER):
        yield


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """The service logs: a logger cached here would escape ``capture_logs`` in later tests."""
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


def stored_in_v1(organization: Organization, code: str = CODE, **fields: Any) -> Integration:
    """An integration of ``code`` whose configuration and set were written in version 1."""
    name = fields.pop("name", f"Cuenta {uuid.uuid4().hex[:6]}")
    fields = {"account_id": f"fake-acct-{uuid.uuid4().hex[:8]}", **fields}
    integration = new_integration(organization, name, public=dict(CREDENTIALS_V1), **fields)
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        provider_code=code, configuration=dict(CONFIGURATION_V1)
    )
    return row(integration)


def row(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def set_of(integration: Integration) -> CredentialSet | None:
    return CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).first()


# The set's columns the run must keep, then the two it writes.
SEALED: tuple[str, ...] = ("ciphertext", "key_id", "version", "credentials_updated_at")
SEALED += ("reencrypted_at", "secret_field_names", "public_fields", "field_schema_version")


def snapshot(integration: Integration) -> tuple[Any, ...]:
    stored, found = row(integration), set_of(integration)
    sealed = found and tuple(
        bytes(v) if isinstance(v, memoryview) else v
        for v in (getattr(found, name) for name in SEALED)
    )
    return (stored.updated_at, stored.configuration, stored.field_schema_version, sealed)


def scene() -> dict[str, Integration]:
    """A: one connected and one disconnected; B (suspended): one connected."""
    org_a, org_b = new_org("A"), new_org("B", OrgStatus.SUSPENDED)
    now = timezone.now()
    return {
        "a1": stored_in_v1(org_a, connection_status="connected"),
        "a2": stored_in_v1(org_a, status="disconnected", deactivated_at=now, disconnected_at=now),
        "b1": stored_in_v1(org_b, connection_status="connected"),
    }


def events(sink: RecordingSink) -> list[Any]:
    return [event for event in sink.events if event.action == MIGRATED]


def updates(queries: CaptureQueriesContext) -> list[str]:
    return [query["sql"] for query in queries.captured_queries if query["sql"].startswith("UPDATE")]


def test_AC_INT_50_migrates_every_section_of_a_and_b() -> None:
    rows = scene()

    report = migrate_field_data(OPERATOR)

    for integration in rows.values():
        stored = row(integration)
        assert (stored.configuration, stored.field_schema_version) == (dict(CONFIGURATION_V3), 3)
    for name in ("a1", "b1"):
        found = set_of(rows[name])
        assert found is not None
        assert (found.public_fields, found.field_schema_version) == (dict(CREDENTIALS_V3), 3)
    assert set_of(rows["a2"]) is None  # a disconnected one keeps only its configuration
    assert (report.migrated, report.skipped, report.failed, report.unregistered) == (5, 0, 0, 0)
    [mine] = [each for each in report.providers if each.provider_code == CODE]
    assert (mine.to_version, mine.migrated, dict(mine.failed)) == (3, 5, {})


def test_AC_INT_50_secrets_key_and_dates_unchanged() -> None:
    integration = stored_in_v1(new_org("A"), connection_status="connected")
    before = snapshot(integration)

    migrate_field_data(OPERATOR)

    after = snapshot(integration)
    assert after[0] == before[0]  # Integration.updated_at
    assert after[3][:6] == before[3][:6]  # ciphertext, key_id, version, dates, secret names
    assert after[3][6:] == (dict(CREDENTIALS_V3), 3)


def test_AC_INT_50_one_event_per_organization_and_provider_without_values(
    recorded: RecordingSink,
) -> None:
    org_a, org_b = new_org("A"), new_org("B", OrgStatus.SUSPENDED)
    for code in (CODE, CODE, OTHER.provider_code):
        stored_in_v1(org_a, code)
    stored_in_v1(org_b)

    migrate_field_data(OPERATOR)

    by_key = {(e.organization_id, e.metadata["provider_code"]): e for e in events(recorded)}
    assert len(events(recorded)) == len(by_key) == 3
    assert set(by_key) == {(org_a.id, CODE), (org_a.id, OTHER.provider_code), (org_b.id, CODE)}
    assert by_key[(org_a.id, CODE)].metadata == {
        "provider_code": CODE,
        "count": 4,
        "from_versions": [1],
        "to_version": 3,
        "os_user": "ops",
    }
    assert all(e.actor == AuditActor.platform_operator(OPERATOR.email) for e in events(recorded))
    text = repr(recorded.events)
    assert [value for value in STORED if value in text] == []


def test_AC_INT_50_second_run_changes_nothing(recorded: RecordingSink) -> None:
    rows = scene()
    migrate_field_data(OPERATOR)
    before = [snapshot(each) for each in rows.values()]
    recorded.clear()

    with CaptureQueriesContext(connection) as queries:
        report = migrate_field_data(OPERATOR)

    assert [snapshot(each) for each in rows.values()] == before
    assert (report.migrated, report.skipped, report.failed) == (0, 0, 0)
    assert updates(queries) == []
    assert events(recorded) == []


def test_AC_INT_50_failed_row_is_skipped_counted_and_logged(recorded: RecordingSink) -> None:
    organization = new_org("A")
    good = stored_in_v1(organization)
    broken = stored_in_v1(organization, RAISING_ADAPTER.provider_code)
    before = snapshot(broken)

    with capture_logs() as logs:
        report = migrate_field_data(OPERATOR)

    assert snapshot(broken) == before
    assert row(good).field_schema_version == 3
    [raising] = [each for each in report.providers if each.provider_code != CODE and each.failed]
    assert dict(raising.failed) == {"step_failed": 2}
    assert (report.failed, report.migrated) == (2, 2)
    failures = [log for log in logs if log["event"] == "integrations.field_data_outdated"]
    assert {
        (log["log_level"], log["operation"], log["kind"], log["stored_version"]) for log in failures
    } == {("error", "command", "step_failed", 1)}
    assert {log["section"] for log in failures} == {"configuration", "credentials"}
    assert {log["integration_id"] for log in failures} == {str(broken.pk)}
    text = repr(logs) + repr(recorded.events)
    assert [value for value in [STEP_MESSAGE, *STORED] if value in text] == []
    assert [e.metadata["provider_code"] for e in events(recorded)] == [CODE]
    batch = [log for log in logs if log["event"] == "integrations.field_data_migrated_batch"]
    assert {(log["provider_code"], log["rows"], log["failed"]) for log in batch} >= {
        (CODE, 2, 0),
        (RAISING_ADAPTER.provider_code, 0, 2),
    }


def test_AC_INT_50_row_already_current_under_lock_is_skipped(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    integration = stored_in_v1(new_org("A"))
    real_pending = service._pending

    def listed_then_edited(*args: Any) -> Any:
        pending = real_pending(*args)
        # Edited (or migrated by another run) between the listing and the lock.
        Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
            configuration={"statement_text": "editada"}, field_schema_version=3
        )
        return pending

    monkeypatch.setattr(service, "_pending", listed_then_edited)

    with CaptureQueriesContext(connection) as queries:
        report = migrate_field_data(OPERATOR)

    assert row(integration).configuration == {"statement_text": "editada"}
    assert (report.migrated, report.skipped) == (1, 1)  # the set migrated, the configuration not
    assert any("FOR NO KEY UPDATE" in query["sql"] for query in queries.captured_queries)
    [event] = events(recorded)
    assert event.metadata["count"] == 1


def test_RF_INT_16_unregistered_provider_is_counted_not_failed(recorded: RecordingSink) -> None:
    gone = stored_in_v1(new_org("A"), "fake_gone")
    before = snapshot(gone)

    report = migrate_field_data(OPERATOR)

    assert snapshot(gone) == before
    assert (report.unregistered, report.failed, report.migrated) == (1, 0, 0)
    [entry] = [each for each in report.providers if each.provider_code == "fake_gone"]
    assert (entry.to_version, entry.unregistered) == (None, 1)
    assert events(recorded) == []


def test_RF_INT_16_dry_run_writes_nothing(recorded: RecordingSink) -> None:
    rows = scene()
    before = [snapshot(each) for each in rows.values()]

    with CaptureQueriesContext(connection) as queries:
        report = migrate_field_data(OPERATOR, dry_run=True)

    assert [snapshot(each) for each in rows.values()] == before
    assert (report.migrated, report.failed, report.dry_run) == (5, 0, True)
    assert updates(queries) == []
    assert not any("FOR " in query["sql"] for query in queries.captured_queries)
    assert events(recorded) == []


def test_RF_INT_16_provider_filter_and_batch_size(recorded: RecordingSink) -> None:
    organization = new_org("A")
    mine = [stored_in_v1(organization) for _ in range(3)]
    other = stored_in_v1(organization, OTHER.provider_code)

    report = migrate_field_data(OPERATOR, provider_code=CODE, batch_size=2)

    assert {row(each).field_schema_version for each in mine} == {3}
    assert row(other).field_schema_version == 1
    assert [each.provider_code for each in report.providers] == [CODE]
    with pytest.raises(ValueError, match="batch_size"):
        migrate_field_data(OPERATOR, batch_size=0)


def test_AC_INT_50_audit_failure_is_logged_and_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    stored_in_v1(new_org("A"))

    def audit_down(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("audit sink down")

    monkeypatch.setattr(service, "record_event", audit_down)

    with capture_logs() as logs, pytest.raises(RuntimeError, match="audit sink down"):
        migrate_field_data(OPERATOR)

    errors = [log for log in logs if log["log_level"] == "error"]
    assert [(log["event"], log["rows"], log["provider_code"]) for log in errors] == [
        ("integrations.field_data_audit_failed", 2, CODE)
    ]


class Held:
    """A ``PATCH`` held inside its transaction once it emitted ``integration.updated``."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.thread: threading.Thread | None = None
        self.written, self.release = threading.Event(), threading.Event()
        real: Callable[..., Any] = update_service.record_event

        def held(action: IntegrationsAuditAction, **kwargs: Any) -> Any:
            event = real(action, **kwargs)
            if threading.current_thread() is self.thread:
                self.written.set()
                assert self.release.wait(PATIENCE)
            return event

        monkeypatch.setattr(update_service, "record_event", held)


def in_thread(target: Callable[[], Any], errors: list[BaseException]) -> threading.Thread:
    def run() -> None:
        try:
            target()
        except BaseException as error:  # handed to the test, which asserts on it
            errors.append(error)
        finally:
            connection.close()

    return threading.Thread(target=run, daemon=True)


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
def test_AC_INT_50_concurrent_patch_keeps_the_patch(monkeypatch: pytest.MonkeyPatch) -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization, connection_status="connected")
    ctx = admin_of(organization)
    patched = {"statement_text": "Kiosco", "amount_hint": "9.90", "has_statement": True}
    hold, errors = Held(monkeypatch), list[BaseException]()

    def patch() -> None:
        with tenant_scope(ctx):
            update_service.update_integration(ctx, integration.pk, {"configuration": patched})

    editor = in_thread(patch, errors)
    command = in_thread(lambda: migrate_field_data(OPERATOR), errors)
    hold.thread = editor
    editor.start()
    try:
        assert hold.written.wait(PATIENCE)  # written, locked and not committed
        command.start()
        assert wait_for_a_blocked_backend()  # the command waits on the integration's lock
    finally:
        hold.release.set()
        editor.join(PATIENCE)
        command.join(PATIENCE)

    assert errors == []
    stored, credential_set = row(integration), set_of(integration)
    assert (stored.configuration, stored.field_schema_version) == (patched, 3)
    assert credential_set is not None
    assert credential_set.field_schema_version == 3
