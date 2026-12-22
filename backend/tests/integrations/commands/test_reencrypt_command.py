"""``integrations_reencrypt_credentials`` (T-INT-15; RF-INT-15, AC-INT-44, ADR-0003 §5.3 and §5.4).

In process with ``call_command`` on the real database, with the sets and the keyring of
``tests/integrations/services/test_reencrypt.py``: two sets of A and one of B sealed with ``K1``,
``K2`` active. ``--check`` counts what each old key still seals and fails while one does;
``--dry-run`` says the same and writes nothing; a set that does not decrypt makes the run exit
non-zero; ``--check`` needs no ``--operator`` (ADR-0003 §5.4), but an ``--operator`` outside
``PLATFORM_OPERATOR_EMAILS`` is refused in every mode before anything is read. The service is
never called inside an outer ``transaction.atomic()``, or the event of an interrupted run would
roll back with it. Output and logs carry key ids and counts only (C-06, C-16).
"""

from __future__ import annotations

import getpass
from collections.abc import MutableMapping
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.integrations.management.commands import integrations_reencrypt_credentials as command
from apps.integrations.models import CredentialSet
from tests.integrations.services.test_reencrypt import (
    K1,
    K2,
    _text,
    no_cached_loggers,
    recorded,
    rotated,
    secrets_of,
    stored,
)
from tests.tenancy.locking import PLATFORM

__all__ = ["no_cached_loggers", "recorded", "rotated"]

pytestmark = pytest.mark.django_db

NAME = "integrations_reencrypt_credentials"
OPERATOR = "ops@hub.test"
REFUSED_EVENT = "integrations.platform_operator_refused"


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


def snapshot() -> list[tuple[Any, ...]]:
    rows = CredentialSet.objects.unscoped(PLATFORM).order_by("pk")
    return [
        (row.pk, row.key_id, bytes(row.ciphertext), row.reencrypted_at, row.credentials_updated_at)
        for row in rows
    ]


def assert_no_secret(*texts: str) -> None:
    text = "\n".join(texts)
    for name in ("a1", "a2", "b1"):
        for value in secrets_of(name).values():
            assert value not in text
    for key in (K1, K2):
        assert _text(key) not in text
        assert key.hex() not in text
    assert OPERATOR not in text


def log_text(logs: list[MutableMapping[str, Any]]) -> str:
    return repr(logs)


def test_AC_INT_44_check_reports_remaining_and_fails_while_old_key_used(
    rotated: dict[str, list[CredentialSet]], recorded: RecordingSink
) -> None:
    before = snapshot()

    with capture_logs() as logs:
        code, out, err = run("--check", operator=None)

    assert code == 1
    assert "k1: 3" in out.splitlines()
    assert "k2" in out  # the active key is named, as the target
    assert "rotation is not done" in err
    assert snapshot() == before
    assert recorded.events == []
    assert_no_secret(out, err, log_text(logs))


def test_AC_INT_44_check_passes_when_done(
    rotated: dict[str, list[CredentialSet]],
    recorded: RecordingSink,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The service runs outside any atomic block the command could open: an interrupted run
    # commits the event of the sets it already re-encrypted (ADR-0003 §6).
    outer = len(connection.atomic_blocks)
    depths: list[int] = []
    service = command.reencrypt_credentials

    def spy(*args: Any, **kwargs: Any) -> Any:
        depths.append(len(connection.atomic_blocks))
        return service(*args, **kwargs)

    monkeypatch.setattr(command, "reencrypt_credentials", spy)

    with capture_logs() as logs:
        reencrypted = run("--batch-size", "2")
        checked = run("--check", operator=None)

    assert depths == [outer]
    assert reencrypted[0] == 0
    assert "reencrypted=3 skipped=0 failed=0" in reencrypted[1]
    assert {stored(each).key_id for each in rotated["A"] + rotated["B"]} == {"k2"}
    code, out, _ = checked
    assert code == 0
    assert "No credential set is left off the active key k2." in out
    assert_no_secret(*reencrypted[1:], *checked[1:], log_text(logs))


def test_AC_INT_44_exit_code_nonzero_on_failed_set(
    rotated: dict[str, list[CredentialSet]], recorded: RecordingSink
) -> None:
    broken, healthy = rotated["A"]
    # Its blob moved to another row: the additional data no longer matches (bad tag).
    CredentialSet.objects.unscoped(PLATFORM).filter(pk=broken.pk).update(
        ciphertext=bytes(stored(healthy).ciphertext)
    )

    with capture_logs() as logs:
        code, out, err = run()

    assert code == 1
    assert "reencrypted=2 skipped=0 failed=1" in out
    assert "1 credential set could not be re-encrypted" in err
    assert stored(broken).key_id == "k1"
    assert stored(healthy).key_id == "k2"
    # It stays pending, so --check keeps failing until it is fixed.
    assert run("--check", operator=None)[0] == 1
    assert_no_secret(out, err, log_text(logs))


def test_RF_INT_15_dry_run_writes_nothing(
    rotated: dict[str, list[CredentialSet]],
    recorded: RecordingSink,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("--dry-run must not re-encrypt")

    monkeypatch.setattr(command, "reencrypt_credentials", never)
    before = snapshot()

    with capture_logs() as logs:
        code, out, err = run("--dry-run")

    assert code == 0
    assert "k1: 3" in out.splitlines()
    assert "Dry run: nothing was written." in out
    assert snapshot() == before
    assert recorded.events == []
    assert_no_secret(out, err, log_text(logs))


@pytest.mark.parametrize("mode", [(), ("--dry-run",), ("--check",)])
@pytest.mark.parametrize("value", ["intruso@hub.test", "ops@hub.test.evil", " "])
def test_RF_INT_15_operator_outside_allowlist_is_rejected(
    rotated: dict[str, list[CredentialSet]],
    recorded: RecordingSink,
    mode: tuple[str, ...],
    value: str,
) -> None:
    before = snapshot()

    with capture_logs() as logs:
        code, out, err = run(*mode, operator=value)

    assert code == 2
    assert out == ""
    assert [entry for entry in logs if entry["event"] == REFUSED_EVENT] == [
        {"event": REFUSED_EVENT, "log_level": "warning", "command": NAME, "os_user": "deploy"}
    ]
    assert snapshot() == before
    assert recorded.events == []
    if value.strip():
        assert value not in err
        assert value not in log_text(logs)


@pytest.mark.parametrize("mode", [(), ("--dry-run",)], ids=["run", "dry-run"])
def test_RF_INT_15_run_and_dry_run_without_operator_exit_2(
    rotated: dict[str, list[CredentialSet]],
    recorded: RecordingSink,
    monkeypatch: pytest.MonkeyPatch,
    mode: tuple[str, ...],
) -> None:
    """Only ``--check`` runs without ``--operator`` (ADR-0003 §5.4); the others refuse first."""

    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("without --operator nothing is re-encrypted")

    monkeypatch.setattr(command, "reencrypt_credentials", never)
    before = snapshot()

    with capture_logs() as logs:
        code, out, err = run(*mode, operator=None)

    assert code == 2
    assert out == ""
    assert "--operator" in err
    assert snapshot() == before
    assert recorded.events == []
    assert_no_secret(out, err, log_text(logs))
