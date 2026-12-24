"""``integrations_migrate_field_data --operator O [--provider P] [--batch-size N] [--dry-run]`` or
``--check``.

Persists the stored field data in the current schema version of its adapter (RF-INT-16, AC-INT-50,
design.md §12.5): by organization, per registered provider (or the one of ``--provider``), in
batches of ``--batch-size`` rows (default 100): its integrations, each one in its own short
transaction with its credential set, then its branch links, each one in its own
(``services.migrate_field_data``, design.md §12.8). It is idempotent and can be cut and resumed.
Run it after the new version is deployed and confirmed, and check before and after (design.md
§12.6): ``--check`` only reads (``services.check_field_data``): per provider, the sections in an
earlier version, the ones that can't be used (also at the current version) and the ones newer than
the adapter.
``--dry-run`` walks the same rows as a run, without locks, writes nor events. ``--operator`` is
required to migrate and for ``--dry-run``; ``--check`` runs without it (as ADR-0003 §5.4), but one
given with it is checked all the same. It must be an email of ``PLATFORM_OPERATOR_EMAILS``,
checked by ``apps.common.platform_operators`` as every operator command does: a refusal logs one
WARNING ``integrations.platform_operator_refused`` with the command and the OS user only.

The service is called outside any ``transaction.atomic()``: an interrupted run commits the audit
event of the rows it already migrated and re-raises; an outer atomic block would roll that event
back with it (ADR-0003 §6). The command then says the run is incomplete and can be resumed.

Exit codes: ``0`` done (no section failed, or ``--check`` with nothing left); ``1`` some section
could not be migrated (logged as ``integrations.field_data_outdated``; a ``--dry-run`` that
finds one too), the run or ``--check`` stopped before the end (only the error's type is named),
or ``--check`` with some section left; ``2`` a bad argument (argparse's own code, and ours for a
missing ``--operator`` or one not in the allowlist).
Every count is of sections (a configuration, a credential set or a branch link's data), except
``unregistered``, of integrations. Output carries provider codes, versions, ``kind`` and counts
only: never a value, a field name, an integration or link id nor the operator's email (C-06,
C-16).
"""

from __future__ import annotations

from argparse import ArgumentParser
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.common.platform_operators import OperatorNotAllowedError, checked_operator, os_user
from apps.integrations.management.arguments import positive_int
from apps.integrations.services.check_field_data import check_field_data
from apps.integrations.services.migrate_field_data import (
    DEFAULT_BATCH_SIZE,
    MigrationReport,
    migrate_field_data,
)
from apps.tenancy.services.platform_org import Operator

INCOMPLETE_EXIT = 1
USAGE_EXIT = 2
OPERATOR_REFUSED_EVENT = "integrations.platform_operator_refused"


def _sections(count: int) -> str:
    return f"{count} section{'' if count == 1 else 's'}"


class Command(BaseCommand):
    help = (
        "Write the stored field data in the current schema version of its adapter, or report "
        "what is left (platform operator only)."
    )

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument(
            "--operator",
            help="Your email in PLATFORM_OPERATOR_EMAILS; audited with the OS user. Required "
            "except with --check.",
        )
        parser.add_argument("--provider", help="Only this provider code.")
        parser.add_argument(
            "--batch-size",
            type=positive_int,
            default=DEFAULT_BATCH_SIZE,
            help=f"Rows (integrations or branch links) per batch (default {DEFAULT_BATCH_SIZE}).",
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be migrated; write nothing.",
        )
        mode.add_argument(
            "--check",
            action="store_true",
            help="Report the sections left per provider; exit 1 while any is left.",
        )

    def handle(
        self,
        *args: Any,
        operator: str | None,
        provider: str | None,
        batch_size: int,
        dry_run: bool,
        check: bool,
        **options: Any,
    ) -> None:
        actor = None if operator is None else self.operator(operator)
        if check:
            self.report_check(provider, batch_size)
            return
        if actor is None:
            needed = "--dry-run needs" if dry_run else "migrating needs"
            raise CommandError(f"{needed} --operator", returncode=USAGE_EXIT)
        try:
            report = migrate_field_data(
                actor, provider_code=provider, batch_size=batch_size, dry_run=dry_run
            )
        except Exception as error:
            # The error's text could carry data: only its type is named (C-06).
            raise CommandError(
                f"The run stopped before the end ({type(error).__name__}); what it already "
                "migrated stays migrated. Run it again to resume; --check shows what is left.",
                returncode=INCOMPLETE_EXIT,
            ) from None
        self.report_run(report)

    def operator(self, value: str) -> Operator:
        command = type(self).__module__.rpartition(".")[2]  # the name manage.py runs it by
        try:
            email = checked_operator(value, event=OPERATOR_REFUSED_EVENT, command=command)
        except OperatorNotAllowedError as error:
            raise CommandError(str(error), returncode=USAGE_EXIT) from None
        return Operator(email=email, os_user=os_user())

    def report_check(self, provider: str | None, batch_size: int) -> None:
        try:
            providers = check_field_data(provider_code=provider, chunk_size=batch_size)
        except Exception as error:
            # The error's text could carry data: only its type is named (C-06), as in the run.
            raise CommandError(
                f"The check stopped before the end ({type(error).__name__}); it wrote nothing. "
                "Run it again.",
                returncode=INCOMPLETE_EXIT,
            ) from None
        for each in providers:
            self.stdout.write(
                f"{each.provider_code}: version={each.version or '-'} "
                f"outdated_sections={each.outdated} failing_sections={each.failing} "
                f"newer_sections={each.newer} unregistered_integrations={each.unregistered}"
            )
        left = sum(each.left for each in providers)
        if left:
            raise CommandError(
                f"{_sections(left)} are not usable in the current version yet (the ones that "
                "fail are in integrations.field_data_outdated in the log); the migration is not "
                "done.",
                returncode=INCOMPLETE_EXIT,
            )
        self.stdout.write("Every stored section is in the current version and valid.")

    def report_run(self, report: MigrationReport) -> None:
        for each in report.providers:
            failed = sum(each.failed.values())
            kinds = ",".join(f"{kind}={count}" for kind, count in sorted(each.failed.items()))
            self.stdout.write(
                f"{each.provider_code}: to_version={each.to_version or '-'} "
                f"migrated_sections={each.migrated} skipped_sections={each.skipped} "
                f"failed_sections={failed}{f' ({kinds})' if kinds else ''} "
                f"unregistered_integrations={each.unregistered}"
            )
        if report.dry_run:
            self.stdout.write("Dry run: nothing was written.")
        if report.failed:
            raise CommandError(
                f"{_sections(report.failed)} could not be migrated (see "
                "integrations.field_data_outdated in the log); they stay pending. Fix the step "
                "and run it again; --check shows what is left.",
                returncode=INCOMPLETE_EXIT,
            )
