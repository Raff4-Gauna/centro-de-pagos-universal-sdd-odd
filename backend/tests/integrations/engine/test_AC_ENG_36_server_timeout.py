"""AC-ENG-36, second part (RNF-ENG-01, design §3.13 "Servidor", ADR-0014, Q-334 a)).

``config/gunicorn.conf.py`` sets ``timeout`` as a literal: it must not import the engine (that
would load ``apps.integrations`` in the master and break the reload rule of its docstring). This
test ties the literal to the engine: it runs the file as ``test_RN_PLT_05_gunicorn_logging.py``
does (``runpy``, with the environment of ``tests.conftest.django_env``) and checks that the value
is set in the file, not gunicorn's default, and covers ``MAX_OPERATION_TIME`` plus a margin.

A ``--timeout`` in ``GUNICORN_CMD_ARGS`` overrides the file and this test does not see it; the
comment in the file says so.
"""

from __future__ import annotations

import os
import runpy
import secrets
from datetime import timedelta
from typing import Any

import pytest

from apps.integrations.engine import MAX_OPERATION_TIME
from tests.conftest import BACKEND_DIR, django_env

CONF = BACKEND_DIR / "config" / "gunicorn.conf.py"

# Q-334 a): the request of 04 that invokes one engine operation also does its own work around it
# (authorization, reading and writing the integration, auditing, the response; 04 design.md §6.3),
# and a sync worker that goes over ``timeout`` is killed mid-request. 15 s on top of the engine's
# maximum leaves that work room without letting a stuck worker live much longer.
SERVER_MARGIN = timedelta(seconds=15)


def load_conf(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    values = {
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DATABASE_URL": "postgres://hub@localhost:5432/hub",
        "REDIS_URL": "redis://localhost:6379/0",
        "LOG_LEVEL": "INFO",
    }
    env = django_env("config.settings.test", values)
    for key in list(os.environ):
        if key not in env:
            monkeypatch.delenv(key)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return runpy.run_path(str(CONF))


def test_AC_ENG_36_gunicorn_timeout_is_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    conf = load_conf(monkeypatch)
    # Set in the file: gunicorn's default (30 s) would leave no margin over the engine's maximum.
    assert "timeout" in conf
    assert isinstance(conf["timeout"], int)
    assert not isinstance(conf["timeout"], bool)


def test_AC_ENG_36_gunicorn_timeout_covers_engine_max_plus_margin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conf = load_conf(monkeypatch)
    assert conf["timeout"] >= (MAX_OPERATION_TIME + SERVER_MARGIN).total_seconds()
