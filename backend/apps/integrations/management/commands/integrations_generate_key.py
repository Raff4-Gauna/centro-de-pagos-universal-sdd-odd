"""``manage.py integrations_generate_key``: a new master key for the keyring (ADR-0003 §4).

Prints 32 random bytes (``secrets``) in base64url without padding, **once**, as the only line of
``stdout``, for the operator to put in ``INTEGRATIONS_CREDENTIAL_KEYS`` as ``<id>:<key>``. The key
is never stored, never goes through the logger nor ``stderr`` (which carries the hint only), and is
never an argument of anything. It runs without a keyring: it is the one process
``IntegrationsConfig.ready()`` lets start without one (Q-435), and it needs no system check.
"""

from __future__ import annotations

import base64
import secrets
from typing import Any, ClassVar

from django.core.management.base import BaseCommand

from apps.integrations.keyring import KEY_BYTES

HINT = (
    "Add it to INTEGRATIONS_CREDENTIAL_KEYS as <id>:<key> (id: ^[a-z0-9-]{1,32}$, never 'test') "
    "and name that id in INTEGRATIONS_CREDENTIAL_ACTIVE_KEY to encrypt with it (ADR-0003 §4, §5)."
)


def new_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(KEY_BYTES)).decode("ascii").rstrip("=")


class Command(BaseCommand):
    help = "Print a new 32-byte master key for the credential keyring, once, on stdout."
    # Runs where no keyring exists yet; no system check concerns it.
    requires_system_checks: ClassVar[list[str]] = []  # type: ignore[misc]

    def handle(self, *args: Any, **options: Any) -> None:
        self.stdout.write(new_key())
        self.stderr.write(HINT)
