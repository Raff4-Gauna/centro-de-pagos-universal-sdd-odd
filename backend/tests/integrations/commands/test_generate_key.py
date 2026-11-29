"""``integrations_generate_key`` (ADR-0003 §4, RNF-INT-02): a new key, once, never logged.

In process with ``call_command``; the start without a keyring (Q-435) is in
``tests/integrations/test_keyring_settings.py``.
"""

from __future__ import annotations

import base64
import logging
from io import StringIO

import pytest
from django.core.management import call_command

from apps.integrations.keyring import KEY_BYTES, parse_keyring
from apps.integrations.management.commands.integrations_generate_key import HINT


def generate() -> tuple[str, str]:
    stdout, stderr = StringIO(), StringIO()
    call_command("integrations_generate_key", stdout=stdout, stderr=stderr)
    return stdout.getvalue(), stderr.getvalue()


def test_RNF_INT_02_generate_key_prints_once_and_never_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

    stdout, stderr = generate()

    [key] = stdout.splitlines()
    assert stdout == f"{key}\n"
    assert len(key) == 43
    assert len(base64.urlsafe_b64decode(key + "=")) == KEY_BYTES
    assert parse_keyring(f"dev-1:{key}", "dev-1").active_key() == base64.urlsafe_b64decode(
        key + "="
    )
    # The hint goes to stderr, without the key; no logger ever sees it.
    assert stderr.strip() == HINT
    assert key not in stderr
    assert key not in caplog.text
    for record in caplog.records:
        assert key not in record.getMessage()
        assert key not in repr(record.args)


def test_RNF_INT_02_generate_key_is_new_every_time() -> None:
    keys = {generate()[0] for _ in range(20)}

    assert len(keys) == 20
