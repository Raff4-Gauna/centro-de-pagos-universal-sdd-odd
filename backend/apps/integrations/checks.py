"""Startup checks of integrations (ADR-0003 §4, RNF-INT-02, Q-435, design.md §10).

``require_keyring()`` runs in ``IntegrationsConfig.ready()``, not as a Django system check:
gunicorn and Celery never run the checks, and a process that cannot read or write credentials must
not even start. It raises ``ImproperlyConfigured`` when:

- the keyring is missing or invalid (``apps.integrations.keyring.parse_keyring``): the message
  names the variables and the id or position at fault, never a key;
- ``INTEGRATIONS_REJECT_TEST_KEYRING`` is on (``prod.py``) and the keyring holds the reserved id
  ``test`` or, under any id, the bytes of the synthetic keyring of ``config.settings.test``;
- that same setting is on and, under any id, a key is one byte repeated 32 times (``0x00``,
  ``0x01``, ``0xff``…): the fictitious keys of CI and of the tests' subprocesses, and the obvious
  ones a person would type, never start in prod (Q-436).

Both prod checks look at every key of the keyring, always, with ``hmac.compare_digest`` (a
comparison of fixed length whose time does not depend on where the bytes differ) and accumulate
the result without stopping at the first match: neither the answer nor its timing says which key,
id or byte matched. The messages name the rule, never a key nor its id.

``config.settings.test`` sets that synthetic keyring itself, so the suite always starts. The only
process that starts without a keyring is ``integrations_generate_key`` run through ``manage.py``,
``django-admin`` or ``python -m django`` (Q-435): it is how the first key of an environment is
made. ``generating_a_key(argv)`` decides it from the command line only; nothing else is exempt.

``check_pending_charges_port`` is a Django system check (``integrations.E001``, RN-INT-24,
design.md §3.7): ``apps.charges`` installed while ``INTEGRATIONS_PENDING_CHARGES_PORT`` still names
``NoChargesModule``. It registers itself when ``ready()`` imports this module. The processes that
never run checks are covered by ``services.ports.get_pending_charges_port``, which refuses to hand
out the port in that same case.

``check_no_fake_provider_in_prod`` is another system check (``integrations.E002``, RNF-INT-07,
design.md §3.6, §10): the ``fake`` provider registered in prod, flag on or off. It moves no money
and confirms whatever its script says, so it is for dev and test only. Prod is
``INTEGRATIONS_REJECT_TEST_KEYRING``, the setting only ``prod.py`` turns on for this app. The
missing flag of a registered provider is the engine loader's (AC-ENG-29), not a check here.
"""

from __future__ import annotations

import hmac
from collections.abc import Sequence
from pathlib import PurePath
from typing import Any, Final

from django.apps import AppConfig
from django.conf import settings
from django.core.checks import CheckMessage, register
from django.core.checks import Error as CheckError
from django.core.exceptions import ImproperlyConfigured

from apps.integrations.engine import get_registry
from apps.integrations.keyring import (
    TEST_KEYRING_ACTIVE_ID,
    TEST_KEYRING_KEY,
    Keyring,
    KeyringError,
    get_keyring,
)
from apps.integrations.services.ports import MISSING_CHARGES_PORT, charges_port_missing

FAKE_PROVIDER_IN_PROD: Final = "integrations.E002"
FAKE_PROVIDER_CODE: Final = "fake"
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


def _keys(keyring: Keyring) -> list[bytes]:
    return [key for key_id in keyring.ids if (key := keyring.get(key_id)) is not None]


def _holds_test_keyring(keyring: Keyring) -> bool:
    found = TEST_KEYRING_ACTIVE_ID in keyring.ids
    for key in _keys(keyring):
        # Every key compared, in constant time: neither the answer nor its timing names one.
        found |= hmac.compare_digest(key, TEST_KEYRING_KEY)
    return found


def _holds_repeated_byte_key(keyring: Keyring) -> bool:
    """A key that is its own first byte 32 times (Q-436); every key, always compared."""
    found = False
    for key in _keys(keyring):
        found |= hmac.compare_digest(key, key[:1] * len(key))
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
    if not settings.INTEGRATIONS_REJECT_TEST_KEYRING:
        return
    # Both computed before deciding: the order of the rules says nothing about the keys.
    test_keyring, repeated_byte = _holds_test_keyring(keyring), _holds_repeated_byte_key(keyring)
    if test_keyring:
        raise ImproperlyConfigured(
            f"{_VARIABLES}: the synthetic keyring of the tests (id {TEST_KEYRING_ACTIVE_ID!r} or "
            f"its key) is refused here; {_HINT}"
        )
    if repeated_byte:
        raise ImproperlyConfigured(
            f"{_VARIABLES}: a key made of one repeated byte is refused here (Q-436); {_HINT}"
        )


@register()
def check_pending_charges_port(
    app_configs: Sequence[AppConfig] | None, **kwargs: Any
) -> list[CheckMessage]:
    """``apps.charges`` without its own ``PendingChargesPort`` (RN-INT-24, design.md §3.7)."""
    if not charges_port_missing():
        return []
    return [CheckError(MISSING_CHARGES_PORT, id="integrations.E001")]


@register()
def check_no_fake_provider_in_prod(
    app_configs: Sequence[AppConfig] | None, **kwargs: Any
) -> list[CheckMessage]:
    """The ``fake`` provider registered where prod settings run (RNF-INT-07, design.md §10)."""
    if not settings.INTEGRATIONS_REJECT_TEST_KEYRING:
        return []
    if FAKE_PROVIDER_CODE not in get_registry().codes():
        return []
    return [
        CheckError(
            "INTEGRATIONS_PROVIDERS: the fake provider is registered in prod",
            hint="Remove it from INTEGRATIONS_PROVIDERS: it is for dev and test only.",
            id=FAKE_PROVIDER_IN_PROD,
        )
    ]
