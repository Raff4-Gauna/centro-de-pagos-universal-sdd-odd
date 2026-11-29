"""App config of ``apps.integrations`` (SPEC-04, design.md §3.1)."""

from __future__ import annotations

import sys

from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    name = "apps.integrations"
    label = "integrations"

    def ready(self) -> None:
        """Refuses to start without a valid keyring (ADR-0003 §4, Q-435; ``checks.py``).

        Here, not as a system check: gunicorn and Celery never run checks. The one exception is
        ``integrations_generate_key`` on the command line, which makes the first key.
        """
        from apps.integrations import checks

        if not checks.generating_a_key(sys.argv):
            checks.require_keyring()
