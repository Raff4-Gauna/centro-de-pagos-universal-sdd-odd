"""The ``branch_link`` section in the field data migration (AC-INT-50, Q-453 a); design.md §12.5,
§12.8; T-INT-61).

With the adapters of ``test_branch_link_field_data.py`` (``branch_link`` in version 2) and links of
A and B (an inactive one and a suspended organization) written in version 1, their integrations
already current: ``--check`` counts the links' sections; the command carries each link under its
own lock, in its own transaction, without touching its date; its sections count in the
organization's ``integration.field_data_migrated``; a second run changes nothing; a dry run writes
nothing; a link that can't be carried is not written, is counted and logged with its
``branch_link_id``. Synthetic values.
"""

from __future__ import annotations

import getpass
from collections.abc import Callable
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus
from apps.integrations.services import migrate_branch_link_data as links_service
from apps.integrations.services import migrate_field_data as service
from apps.integrations.services.check_field_data import check_field_data
from apps.integrations.services.migrate_field_data import migrate_field_data
from apps.tenancy.services.platform_org import Operator
from tests.integrations.commands.test_migrate_field_data_command import line_of, run
from tests.integrations.services.test_branch_link_field_data import (
    BROKEN_ADAPTER,
    DATA_V1,
    DATA_V2,
    LINKS_ADAPTER,
    STORED,
    linked_in_v1,
    links,
    links_registered,
    no_cached_loggers,
    outdated,
    recorded,
    stored,
)
from tests.integrations.services.test_migrate_field_data import events, updates
from tests.tenancy.locking import new_org

__all__ = ["links_registered", "no_cached_loggers", "recorded"]

pytestmark = pytest.mark.django_db

CODE = LINKS_ADAPTER.provider_code
BROKEN = BROKEN_ADAPTER.provider_code
OPERATOR = Operator(email="ops@hub.test", os_user="ops")


@pytest.fixture(autouse=True)
def os_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(getpass, "getuser", lambda: "deploy")


def scene() -> dict[str, Any]:
    """A: two links (one inactive); B (suspended): one link. All in version 1."""
    org_a, org_b = new_org("A"), new_org("B", OrgStatus.SUSPENDED)
    inactive: dict[str, Any] = {"is_active": False, "deactivated_at": timezone.now()}
    return {
        "org_a": org_a,
        "org_b": org_b,
        "a1": linked_in_v1(org_a),
        "a2": linked_in_v1(org_a, **inactive),
        "b1": linked_in_v1(org_b),
    }


def test_AC_INT_50_command_migrates_branch_link_data(recorded: RecordingSink) -> None:
    rows = scene()
    found = [rows[name] for name in ("a1", "a2", "b1")]
    dates = [stored(link)[2] for link in found]

    code, out, _ = run("--check", operator=None)
    assert code == 1
    assert "outdated_sections=3 failing_sections=0 newer_sections=0" in line_of(out, CODE)

    with capture_logs() as logs:
        code, out, _ = run()

    assert code == 0
    assert "migrated_sections=3 skipped_sections=0 failed_sections=0" in line_of(out, CODE)
    assert [stored(link) for link in found] == [(dict(DATA_V2), 2, date) for date in dates]
    by_org = {e.organization_id: e.metadata for e in events(recorded)}
    assert by_org == {
        rows[org].id: {
            "provider_code": CODE,
            "count": count,
            "from_versions": [1],
            "to_version": 2,
            "os_user": "deploy",
        }
        for org, count in (("org_a", 2), ("org_b", 1))
    }
    assert [value for value in STORED if value in repr(logs) + repr(recorded.events)] == []
    assert run("--check", operator=None)[0] == 0

    recorded.clear()
    with CaptureQueriesContext(connection) as queries:
        assert run()[0] == 0  # a second run changes nothing
    assert updates(queries) == []
    assert events(recorded) == []


def test_AC_INT_50_branch_link_is_locked_and_skipped_when_current(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    link = linked_in_v1(new_org("A"))
    real_pending = links_service.pending_links

    def listed_then_written(*args: Any) -> Any:
        pending = real_pending(*args)
        links(link).update(data={"address": "fake-new"}, field_schema_version=2)
        return pending

    monkeypatch.setattr(links_service, "pending_links", listed_then_written)

    with CaptureQueriesContext(connection) as queries:
        report = migrate_field_data(OPERATOR)

    assert stored(link)[:2] == ({"address": "fake-new"}, 2)
    assert (report.migrated, report.skipped) == (0, 1)
    locked = [q["sql"] for q in queries.captured_queries if "FOR NO KEY UPDATE" in q["sql"]]
    assert any("integrations_branchlink" in sql for sql in locked)
    assert events(recorded) == []


def test_AC_INT_50_failed_branch_link_is_counted_and_logged(recorded: RecordingSink) -> None:
    organization = new_org("A")
    good, broken = linked_in_v1(organization), linked_in_v1(organization, BROKEN)
    before = stored(broken)

    with capture_logs() as logs:
        report = migrate_field_data(OPERATOR)

    assert stored(broken) == before
    assert stored(good)[:2] == (dict(DATA_V2), 2)
    assert (report.migrated, report.failed) == (1, 1)
    [entry] = [each for each in report.providers if each.provider_code == BROKEN]
    assert dict(entry.failed) == {"step_failed": 1}
    [failure] = outdated(logs)
    assert failure["branch_link_id"] == str(broken.pk)
    assert "integration_id" not in failure
    assert (failure["section"], failure["operation"], failure["stored_version"]) == (
        "branch_link",
        "command",
        1,
    )
    assert [e.metadata["provider_code"] for e in events(recorded)] == [CODE]
    assert [value for value in STORED if value in repr(logs) + repr(recorded.events)] == []


def test_RF_INT_16_dry_run_writes_no_branch_link(recorded: RecordingSink) -> None:
    rows = scene()
    found = [rows[name] for name in ("a1", "a2", "b1")]
    before = [stored(link) for link in found]

    with CaptureQueriesContext(connection) as queries:
        report = migrate_field_data(OPERATOR, dry_run=True)

    assert [stored(link) for link in found] == before
    assert (report.migrated, report.dry_run) == (3, True)
    assert updates(queries) == []
    assert not any("FOR " in query["sql"] for query in queries.captured_queries)
    assert events(recorded) == []


def test_AC_INT_50_check_counts_branch_link_sections() -> None:
    organization = new_org("A")
    linked_in_v1(organization)
    broken = linked_in_v1(organization, BROKEN)
    newer = linked_in_v1(organization)
    links(newer).update(field_schema_version=7)

    with capture_logs() as logs:
        checks = {each.provider_code: each for each in check_field_data()}

    mine, failing = checks[CODE], checks[BROKEN]
    assert (mine.outdated, mine.failing, mine.newer) == (1, 0, 1)
    assert (failing.outdated, failing.failing, failing.newer) == (1, 1, 0)
    logged = {(log["branch_link_id"], log["kind"]) for log in outdated(logs)}
    assert logged == {(str(broken.pk), "step_failed"), (str(newer.pk), "newer_than_adapter")}
    assert all("integration_id" not in log for log in outdated(logs))
    assert [value for value in STORED if value in repr(logs)] == []


def second_link_interrupted(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """The run stops (``KeyboardInterrupt``) when it gets to its second link."""
    real: Callable[..., Any] = links_service.carry_link
    carried: list[Any] = []

    def interrupted(*args: Any) -> Any:
        carried.append(args[2])
        if len(carried) == 2:
            raise KeyboardInterrupt
        return real(*args)

    monkeypatch.setattr(links_service, "carry_link", interrupted)
    return carried


def test_AC_INT_50_run_cut_among_links_audits_what_it_committed(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    pair = (linked_in_v1(organization), linked_in_v1(organization))
    first, second = sorted(pair, key=lambda link: link.pk)
    carried = second_link_interrupted(monkeypatch)

    with pytest.raises(KeyboardInterrupt):
        migrate_field_data(OPERATOR)

    assert carried == [first.pk, second.pk]
    assert (stored(first)[:2], stored(second)[:2]) == ((dict(DATA_V2), 2), (dict(DATA_V1), 1))
    [event] = events(recorded)
    assert (event.organization_id, event.metadata["count"]) == (organization.id, 1)
    assert event.metadata["from_versions"] == [1]

    monkeypatch.undo()  # launched again: only what was left
    recorded.clear()
    report = migrate_field_data(OPERATOR)

    assert (report.migrated, report.skipped) == (1, 0)
    assert stored(second)[:2] == (dict(DATA_V2), 2)
    assert [e.metadata["count"] for e in events(recorded)] == [1]


def test_AC_INT_50_run_cut_among_links_keeps_the_error_if_its_event_fails(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    organization = new_org("A")
    linked_in_v1(organization)
    linked_in_v1(organization)
    second_link_interrupted(monkeypatch)

    def audit_down(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("audit sink down")

    monkeypatch.setattr(service, "record_event", audit_down)

    # The interrupt, not the audit failure, is what the operator sees.
    with capture_logs() as logs, pytest.raises(KeyboardInterrupt):
        migrate_field_data(OPERATOR)

    errors = [log for log in logs if log["log_level"] == "error"]
    assert [(log["event"], log["rows"], log["provider_code"]) for log in errors] == [
        ("integrations.field_data_audit_failed", 1, CODE)
    ]
    assert events(recorded) == []
