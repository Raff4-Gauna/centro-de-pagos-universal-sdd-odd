"""``integrations_reencrypt_credentials --operator O [--batch-size N] [--dry-run]`` or ``--check``.

Steps 3 and 4 of the key rotation of ADR-0003 §5 (RF-INT-15, AC-INT-44): with the new key already
active, re-encrypts every credential set still sealed with an old one (``services.reencrypt``), by
organization and in batches of ``--batch-size`` (default 100), each set in its own short
transaction. It is idempotent and can be cut and resumed. ``--dry-run`` and ``--check`` (exclusive)
only read: how many sets each old key still seals (``pending_by_key``). ``--operator`` is required
to re-encrypt and for ``--dry-run``; ``--check`` runs without it (ADR-0003 §5.4, owner's decision of
2026-12-03), but one given with it is checked all the same. It must be an email of
``PLATFORM_OPERATOR_EMAILS``, checked by ``apps.common.platform_operators`` as every operator
command does (Q-241, Q-242): a refusal logs one WARNING ``integrations.platform_operator_refused``
with the command and the OS user only.

The service is called outside any ``transaction.atomic()``: an interrupted run commits the audit
event of the sets it already re-encrypted and re-raises; an outer atomic block would roll that
event back with it (ADR-0003 §6).

Exit codes: ``0`` done (every set re-encrypted, or ``--check`` with nothing left, or a
``--dry-run``); ``1`` some set could not be re-encrypted (logged as
``integrations.reencrypt_failed``), or ``--check`` with some set still off the active key; ``2`` a
bad argument (argparse's own code, and ours for a missing ``--operator`` or one not in the
allowlist). Output carries key ids and counts only: never a value, a ciphertext, a key nor the
operator's email (C-06, C-16).
"""

from __future__ import annotations

from argparse import ArgumentParser, ArgumentTypeError
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.common.platform_operators import OperatorNotAllowedError, checked_operator, os_user
from apps.integrations.keyring import get_keyring
from apps.integrations.services.reencrypt import (
    DEFAULT_BATCH_SIZE,
    ReencryptResult,
    pending_by_key,
    reencrypt_credentials,
)
from apps.tenancy.services.platform_org import Operator

INCOMPLETE_EXIT = 1
USAGE_EXIT = 2
OPERATOR_REFUSED_EVENT = "integrations.platform_operator_refused"


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise ArgumentTypeError("must be a positive integer") from None
    if number < 1:
        raise ArgumentTypeError("must be a positive integer")
    return number


def _sets(count: int) -> str:
    return f"{count} credential set{'' if count == 1 else 's'}"


class Command(BaseCommand):
    help = (
        "Re-encrypt the stored credential sets with the active master key, or report what is "
        "left (platform operator only)."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--operator",
            help="Your email in PLATFORM_OPERATOR_EMAILS; audited with the OS user. Required "
            "except with --check.",
        )
        parser.add_argument(
            "--batch-size",
            type=positive_int,
            default=DEFAULT_BATCH_SIZE,
            help=f"Sets per batch (default {DEFAULT_BATCH_SIZE}).",
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be re-encrypted; write nothing.",
        )
        mode.add_argument(
            "--check",
            action="store_true",
            help="Report the sets left per old key; exit 1 while any is left.",
        )

    def handle(
        self,
        *args: Any,
        operator: str | None,
        batch_size: int,
        dry_run: bool,
        check: bool,
        **options: Any,
    ) -> None:
        actor = None if operator is None else self.operator(operator)
        if check or dry_run:
            if actor is None and not check:
                raise CommandError("--dry-run needs --operator", returncode=USAGE_EXIT)
            self.report_pending(check=check)
            return
        if actor is None:
            raise CommandError("--operator is required to re-encrypt", returncode=USAGE_EXIT)
        result = reencrypt_credentials(actor, batch_size=batch_size)
        self.report_run(result)

    def operator(self, value: str) -> Operator:
        command = type(self).__module__.rpartition(".")[2]  # the name manage.py runs it by
        try:
            email = checked_operator(value, event=OPERATOR_REFUSED_EVENT, command=command)
        except OperatorNotAllowedError as error:
            raise CommandError(str(error), returncode=USAGE_EXIT) from None
        return Operator(email=email, os_user=os_user())

    def report_pending(self, *, check: bool) -> None:
        active_id = get_keyring().active_id
        pending = pending_by_key()
        self.stdout.write(f"Active key: {active_id}")
        for key_id, count in pending.items():
            self.stdout.write(f"{key_id}: {count}")
        left = sum(pending.values())
        if not left:
            self.stdout.write(f"No credential set is left off the active key {active_id}.")
        if not check:
            self.stdout.write("Dry run: nothing was written.")
        elif left:
            raise CommandError(
                f"{_sets(left)} still use an old key; the rotation is not done.",
                returncode=INCOMPLETE_EXIT,
            )

    def report_run(self, result: ReencryptResult) -> None:
        self.stdout.write(
            f"reencrypted={result.reencrypted} skipped={result.skipped} failed={result.failed} "
            f"from_key_ids={','.join(result.from_key_ids) or '-'} to_key_id={result.to_key_id}"
        )
        if result.failed:
            raise CommandError(
                f"{_sets(result.failed)} could not be re-encrypted (see "
                "integrations.reencrypt_failed in the log); they stay pending.",
                returncode=INCOMPLETE_EXIT,
            )
