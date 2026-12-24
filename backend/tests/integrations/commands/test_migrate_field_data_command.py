"""``integrations_migrate_field_data`` (T-INT-60; RF-INT-16, AC-INT-50, design.md §12.5 and §12.6).

In process with ``call_command`` on the real database, with the adapters and the rows of
``tests/integrations/services/test_migrate_field_data.py``: the adapter in version 3 and every
section of A and B (a disconnected integration and a suspended organization) written in version 1.
``--check`` counts, per provider, the sections in an earlier version, the ones ``current_section``
refuses (also at the current version) and the ones newer than the adapter, and fails while any is
left; ``--dry-run`` writes nothing; a section that can't be migrated makes the run exit non-zero; a
run cut in the middle says so and can be resumed. ``--check`` needs no ``--operator`` (as ADR-0003
§5.4), but an ``--operator`` outside ``PLATFORM_OPERATOR_EMAILS`` is refused in every mode before
anything is read. Output and logs carry provider codes and counts only (C-06, C-16).
"""

from __future__ import annotations

import getpass
from collections.abc import MutableMapping
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.integrations.management.commands import integrations_migrate_field_data as command
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.services import migrate_field_data as service
from tests.fakes.field_migrations import CONFIGURATION_V3, RAISING_ADAPTER, STEP_MESSAGE
from tests.integrations.services.test_migrate_field_data import (
    CODE,
    OTHER,
    STORED,
    events,
    migrated_registered,
    no_cached_loggers,
    recorded,
    row,
    scene,
    snapshot,
    stored_in_v1,
)
from tests.tenancy.locking import PLATFORM, new_org

__all__ = ["migrated_registered", "no_cached_loggers", "recorded"]

pytestmark = pytest.mark.django_db

NAME = "integrations_migrate_field_data"
OPERATOR = "ops@hub.test"
REFUSED_EVENT = "integrations.platform_operator_refused"
OUTDATED_EVENT = "integrations.field_data_outdated"
GONE = "fake_gone"  # a provider code no adapter registers


@pytest.fixture(autouse=True)
def os_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(getpass, "getuser", lambda: "deploy")


def run(*args: str, operator: str | None = OPERATOR) -> tuple[int, str, str]:
    """Exit code, stdout and stderr of one run (``CommandError`` is the non-zero exit)."""
    stdout, stderr = StringIO(), StringIO()
    given = {} if operator is None else {"operator": operator}
    try:
        call_command(NAME, *args, **given, stdout=stdout, stderr=stderr)
    except CommandError as error:
        stderr.write(str(error))
        return error.returncode, stdout.getvalue(), stderr.getvalue()
    return 0, stdout.getvalue(), stderr.getvalue()


def line_of(out: str, code: str) -> str:
    [line] = [each for each in out.splitlines() if each.startswith(f"{code}:")]
    return line


def assert_no_value(*texts: str) -> None:
    """No stored value nor field name, no step message and no operator email (C-06, C-16)."""
    text = "\n".join(texts)
    assert [value for value in [STEP_MESSAGE, *STORED, OPERATOR] if value in text] == []


def log_text(logs: list[MutableMapping[str, Any]]) -> str:
    return repr(logs)


def all_rows() -> list[tuple[Any, ...]]:
    return [snapshot(each) for each in Integration.objects.unscoped(PLATFORM).order_by("pk")]


def test_AC_INT_50_check_reports_remaining_and_fails(recorded: RecordingSink) -> None:
    scene()
    before = all_rows()

    with capture_logs() as logs:
        code, out, err = run("--check", operator=None)

    assert code == 1
    assert line_of(out, CODE) == (
        f"{CODE}: version=3 outdated_sections=5 failing_sections=0 newer_sections=0 "
        "unregistered_integrations=0"
    )
    assert "migration is not done" in err
    assert all_rows() == before
    assert recorded.events == []
    assert_no_value(out, err, log_text(logs))


def test_AC_INT_50_check_passes_when_done(recorded: RecordingSink) -> None:
    rows = scene()

    first = run()
    with capture_logs() as logs:
        code, out, err = run("--check", operator=None)

    assert first[0] == 0
    assert line_of(first[1], CODE) == (
        f"{CODE}: to_version=3 migrated_sections=5 skipped_sections=0 failed_sections=0 "
        "unregistered_integrations=0"
    )
    assert [row(each).field_schema_version for each in rows.values()] == [3, 3, 3]
    assert code == 0, err
    assert "outdated_sections=0 failing_sections=0 newer_sections=0" in line_of(out, CODE)
    assert "Every stored section is in the current version and valid." in out
    # one event by organization: B's two sections and A's three (a2 has no set)
    assert sorted(e.metadata["count"] for e in events(recorded)) == [2, 3]
    assert_no_value(first[1], first[2], out, err, log_text(logs))


def test_AC_INT_50_check_counts_invalid_data_at_current_version() -> None:
    """Data already in version 3 that no longer validates is not done (design §12.5)."""
    integration = stored_in_v1(new_org("A"))
    run()
    invalid = {**CONFIGURATION_V3, "max_items": 500}  # above the schema's maximum
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(configuration=invalid)

    with capture_logs() as logs:
        code, out, err = run("--check", operator=None)

    assert code == 1
    assert "outdated_sections=0 failing_sections=1 newer_sections=0" in line_of(out, CODE)
    failures = [log for log in logs if log["event"] == OUTDATED_EVENT]
    assert [
        (log["integration_id"], log["kind"], log["section"], log["stored_version"])
        for log in failures
    ] == [(str(integration.pk), "invalid_result", "configuration", 3)]
    assert {(log["log_level"], log["operation"]) for log in failures} == {("error", "command")}
    assert str(integration.pk) not in out + err  # ids go to the log only
    assert_no_value(out, err, log_text(logs))


def test_AC_INT_50_check_counts_newer_than_adapter() -> None:
    """A row a newer deployment wrote (gradual deploy or rollback, Q-454 a)) is not done."""
    integration = stored_in_v1(new_org("A"))
    run()
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).update(
        field_schema_version=4
    )

    with capture_logs() as logs:
        code, out, err = run("--check", operator=None)

    assert code == 1
    assert "outdated_sections=0 failing_sections=0 newer_sections=1" in line_of(out, CODE)
    failures = [log for log in logs if log["event"] == OUTDATED_EVENT]
    assert [(log["kind"], log["section"], log["stored_version"]) for log in failures] == [
        ("newer_than_adapter", "credentials", 4)
    ]
    assert "migration is not done" in err


def test_AC_INT_50_exit_code_nonzero_on_failed_row(recorded: RecordingSink) -> None:
    organization = new_org("A")
    good = stored_in_v1(organization)
    broken = stored_in_v1(organization, RAISING_ADAPTER.provider_code)
    before = snapshot(broken)

    with capture_logs() as logs:
        code, out, err = run()

    assert code == 1
    assert line_of(out, RAISING_ADAPTER.provider_code) == (
        f"{RAISING_ADAPTER.provider_code}: to_version=3 migrated_sections=0 skipped_sections=0 "
        "failed_sections=2 (step_failed=2) unregistered_integrations=0"
    )
    assert "2 sections could not be migrated" in err
    assert "--check" in err
    assert snapshot(broken) == before
    assert row(good).field_schema_version == 3
    assert [e.metadata["provider_code"] for e in events(recorded)] == [CODE]
    assert_no_value(out, err, log_text(logs))
    assert [value for value in [STEP_MESSAGE, *STORED] if value in repr(recorded.events)] == []
    check = run("--check", operator=None)
    assert check[0] == 1
    left = line_of(check[1], RAISING_ADAPTER.provider_code)
    assert "outdated_sections=2 failing_sections=2" in left


def test_AC_INT_50_dry_run_writes_nothing(recorded: RecordingSink) -> None:
    scene()
    before = all_rows()

    with capture_logs() as logs:
        code, out, err = run("--dry-run")

    assert code == 0, err
    assert "migrated_sections=5" in line_of(out, CODE)
    assert "Dry run: nothing was written." in out
    assert all_rows() == before
    assert recorded.events == []
    assert_no_value(out, err, log_text(logs))


def test_AC_INT_50_dry_run_exits_1_on_failing_sections(recorded: RecordingSink) -> None:
    """A dry run that meets sections it can't migrate says so with exit 1 (design §12.5)."""
    organization = new_org("A")
    stored_in_v1(organization)
    broken = stored_in_v1(organization, RAISING_ADAPTER.provider_code)
    before = all_rows()

    with capture_logs() as logs:
        code, out, err = run("--dry-run")

    assert code == 1
    assert "failed_sections=2 (step_failed=2)" in line_of(out, RAISING_ADAPTER.provider_code)
    assert "Dry run: nothing was written." in out
    assert "2 sections could not be migrated" in err
    failures = [log for log in logs if log["event"] == OUTDATED_EVENT]
    assert {(log["integration_id"], log["stored_version"]) for log in failures} == {
        (str(broken.pk), 1)
    }
    assert all_rows() == before
    assert recorded.events == []
    assert_no_value(out, err, log_text(logs))


@pytest.mark.parametrize("mode", [(), ("--dry-run",), ("--check",)], ids=["run", "dry", "check"])
@pytest.mark.parametrize("value", ["intruso@hub.test", "ops@hub.test.evil", " "])
def test_AC_INT_50_operator_outside_allowlist_is_rejected(
    recorded: RecordingSink,
    monkeypatch: pytest.MonkeyPatch,
    mode: tuple[str, ...],
    value: str,
) -> None:
    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a refused operator reads nothing")

    monkeypatch.setattr(command, "migrate_field_data", never)
    monkeypatch.setattr(command, "check_field_data", never)
    scene()
    before = all_rows()

    with capture_logs() as logs:
        code, out, err = run(*mode, operator=value)

    assert code == 2
    assert out == ""
    assert [entry for entry in logs if entry["event"] == REFUSED_EVENT] == [
        {"event": REFUSED_EVENT, "log_level": "warning", "command": NAME, "os_user": "deploy"}
    ]
    assert all_rows() == before
    assert recorded.events == []
    if value.strip():
        assert value not in err + log_text(logs)


@pytest.mark.parametrize("mode", [(), ("--dry-run",)], ids=["run", "dry-run"])
def test_AC_INT_50_run_and_dry_run_without_operator_exit_2(
    recorded: RecordingSink, monkeypatch: pytest.MonkeyPatch, mode: tuple[str, ...]
) -> None:
    """Only ``--check`` runs without ``--operator``; the others refuse before reading."""

    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("without --operator nothing is migrated")

    monkeypatch.setattr(command, "migrate_field_data", never)
    scene()
    before = all_rows()

    code, out, err = run(*mode, operator=None)

    assert (code, out) == (2, "")
    assert "--operator" in err
    assert all_rows() == before
    assert recorded.events == []


def test_AC_INT_50_interrupted_run_says_it_can_be_resumed(
    recorded: RecordingSink, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first organization's audit fails: its rows stay migrated, the run stops there and
    ``--check`` shows the other's (organizations go by id, so either one can be first)."""
    rows = scene()

    def failing(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError(f"audit down {STEP_MESSAGE}")

    monkeypatch.setattr(service, "record_event", failing)
    with capture_logs() as logs:
        code, out, err = run()
    monkeypatch.undo()
    check = run("--check", operator=None)

    assert code == 1
    assert out == ""
    assert "The run stopped before the end (RuntimeError)" in err
    assert "Run it again to resume" in err
    assert "--check" in err
    versions = [row(rows[name]).field_schema_version for name in ("a1", "a2", "b1")]
    assert versions in ([3, 3, 1], [1, 1, 3])  # one organization done, the other untouched
    left = 2 if versions[0] == 3 else 3  # B's two sections, or A's three
    assert check[0] == 1
    assert f"outdated_sections={left} " in line_of(check[1], CODE)
    assert_no_value(out, err, log_text(logs))


def test_AC_INT_50_check_names_only_the_type_of_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """H-18: an error of the check is wrapped as the run's: its type, exit 1, nothing chained."""

    def failing(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError(f"database down {STEP_MESSAGE}")

    monkeypatch.setattr(command, "check_field_data", failing)
    with pytest.raises(CommandError) as raised:
        call_command(NAME, "--check", stdout=StringIO(), stderr=StringIO())

    error = raised.value
    assert error.returncode == 1
    assert "(RuntimeError)" in str(error)
    assert error.__cause__ is None
    assert error.__suppress_context__
    assert_no_value(str(error))


def test_RF_INT_16_provider_filter_limits_the_run(recorded: RecordingSink) -> None:
    organization = new_org("A")
    mine = stored_in_v1(organization)
    other = stored_in_v1(organization, OTHER.provider_code)
    stored_in_v1(organization, GONE)  # out of the registry: not listed under another provider

    check = run("--check", "--provider", OTHER.provider_code, operator=None)
    code, out, err = run("--provider", OTHER.provider_code, "--batch-size", "1")

    assert check[0] == 1
    assert [line.split(":")[0] for line in check[1].splitlines()] == [OTHER.provider_code]
    assert code == 0, err
    assert [line.split(":")[0] for line in out.splitlines()] == [OTHER.provider_code]
    assert "migrated_sections=2" in line_of(out, OTHER.provider_code)
    assert (row(mine).field_schema_version, row(other).field_schema_version) == (1, 3)
    assert [e.metadata["provider_code"] for e in events(recorded)] == [OTHER.provider_code]


def test_RF_INT_16_unregistered_provider_is_counted_not_pending() -> None:
    """Nothing to migrate it to (Q-422 a)): listed, not left, and the check passes."""
    stored_in_v1(new_org("A"), GONE)

    code, out, err = run("--check", operator=None)

    assert code == 0, err
    assert line_of(out, GONE) == (
        f"{GONE}: version=- outdated_sections=0 failing_sections=0 newer_sections=0 "
        "unregistered_integrations=1"
    )


@pytest.mark.parametrize("value", ["0", "-1", "x"])
def test_RF_INT_16_batch_size_must_be_positive(value: str) -> None:
    with pytest.raises(CommandError):
        call_command(NAME, "--batch-size", value, operator=OPERATOR, stdout=StringIO())


def test_RF_INT_16_check_and_dry_run_are_exclusive() -> None:
    with pytest.raises(CommandError):
        call_command(NAME, "--check", "--dry-run", operator=OPERATOR, stdout=StringIO())
