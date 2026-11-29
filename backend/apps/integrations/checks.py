"""Startup checks of integrations (ADR-0003 §4, RNF-INT-02, Q-435, design.md §10).

``require_keyring()`` runs in ``IntegrationsConfig.ready()``, not as a Django system check:
gunicorn and Celery never run the checks, and a process that cannot read or write credentials must
not even start. It raises ``ImproperlyConfigured`` when:

- the keyring is missing or invalid (``apps.integrations.keyring.parse_keyring``): the message
  names the variables and the id or position at fault, never a key;
- ``INTEGRATIONS_REJECT_TEST_KEYRING`` is on (``prod.py``) and the keyring holds the reserved id
  ``test`` or, under any id, the bytes of the synthetic keyring of ``config.settings.test``.

``config.settings.test`` sets that synthetic keyring itself, so the suite always starts. The only
process that starts without a keyring is ``integrations_generate_key`` run through ``manage.py``,
``django-admin`` or ``python -m django`` (Q-435): it is how the first key of an environment is
made. ``generating_a_key(argv)`` decides it from the command line only; nothing else is exempt.
"""

from __future__ import annotations

import hmac
from collections.abc import Sequence
from pathlib import PurePath
from typing import Final

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.integrations.keyring import (
    TEST_KEYRING_ACTIVE_ID,
    TEST_KEYRING_KEY,
    Keyring,
    KeyringError,
    get_keyring,
)

GENERATE_KEY_COMMAND: Final = "integrations_generate_key"
# argv[0] of the Django entry points that dispatch argv[1] as a management command.
_COMMAND_RUNNERS: Final = frozenset({"manage.py", "django-admin", "django-admin.py"})
_VARIABLES: Final = "INTEGRATIONS_CREDENTIAL_KEYS / INTEGRATIONS_CREDENTIAL_ACTIVE_KEY"
_HINT: Final = "generate a key with `python manage.py integrations_generate_key` (ADR-0003 §4)"


def generating_a_key(argv: Sequence[str]) -> bool:
    """``True`` only for ``<runner> integrations_generate_key [options]`` (Q-435)."""
    if len(argv) < 2 or argv[1] != GENERATE_KEY_COMMAND:
        return False
    runner = PurePath(argv[0])
    # python -m django: argv[0] is the path of django/__main__.py.
    return runner.name in _COMMAND_RUNNERS or (
        runner.name == "__main__.py" and runner.parent.name == "django"
    )


def _holds_test_keyring(keyring: Keyring) -> bool:
    if TEST_KEYRING_ACTIVE_ID in keyring.ids:
        return True
    found = False
    for key_id in keyring.ids:
        key = keyring.get(key_id)
        # Every key compared, in constant time: neither the answer nor its timing names one.
        found |= key is not None and hmac.compare_digest(key, TEST_KEYRING_KEY)
    return found


def require_keyring() -> None:
    """Refuses to start without a valid keyring, or with the test one where it is refused."""
    problem = None
    try:
        keyring = get_keyring()
    except KeyringError as error:
        problem = str(error)
    if problem is not None:
        # Raised outside the except: the KeyringError is not even kept as __context__.
        raise ImproperlyConfigured(f"{_VARIABLES}: {problem}; {_HINT}")
    if settings.INTEGRATIONS_REJECT_TEST_KEYRING and _holds_test_keyring(keyring):
        raise ImproperlyConfigured(
            f"{_VARIABLES}: the synthetic keyring of the tests (id {TEST_KEYRING_ACTIVE_ID!r} or "
            f"its key) is refused here; {_HINT}"
        )
