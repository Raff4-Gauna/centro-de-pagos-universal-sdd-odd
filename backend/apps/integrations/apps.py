"""App config of ``apps.integrations`` (SPEC-04, design.md §3.1)."""

from __future__ import annotations

import sys

from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "apps.integrations"
    label = "integrations"

    def ready(self) -> None:
        """Loads the provider adapters (SPEC-03 design §3.8) and refuses to start without a keyring.

        Here, not as a system check: gunicorn and Celery never run checks. Both raise if something
        is wrong (ADR-0003 §4, Q-435; ``checks.py``). The one exception, for the keyring, is
        ``integrations_generate_key`` on the command line, which makes the first key.
        """
        from apps.integrations import checks
        from apps.integrations.engine import loading

        loading.load_providers()
        if not checks.generating_a_key(sys.argv):
            checks.require_keyring()
