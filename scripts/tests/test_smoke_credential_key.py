"""Q-436 (ADR-0003 §4): the smoke's keyring is a new random key per run, never printed.

``scripts/smoke_stack.py`` puts it in ``SMOKE_CREDENTIAL_KEY`` of its own environment, which every
``docker compose`` command inherits and ``infra/docker-compose.ci.yml`` interpolates; prod refuses
a key of one repeated byte, so the override no longer pins one. Docker and HTTP are the fakes of
``smoke_stack_fakes.py``.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path

import pytest
import smoke_pages
import smoke_stack
import yaml
from smoke_stack_fakes import SHA, FakeStack

REPO_ROOT = Path(__file__).resolve().parents[2]
KEY_ENV = smoke_stack.CREDENTIAL_KEY_ENV


@pytest.fixture
def stack(monkeypatch: pytest.MonkeyPatch) -> FakeStack:
    fake = FakeStack()
    monkeypatch.setattr(smoke_stack, "run_command", fake.run)
    monkeypatch.setattr(smoke_stack, "http_get", fake.get)
    monkeypatch.setattr(smoke_pages, "http_get", fake.get)
    monkeypatch.setattr(smoke_stack.time, "sleep", lambda _: None)
    monkeypatch.setenv("GIT_SHA", SHA)
    # Restored (absent) after the test: main() writes it.
    monkeypatch.delenv(KEY_ENV, raising=False)
    return fake


def run(capsys: pytest.CaptureFixture[str]) -> tuple[int, str, str]:
    code = smoke_stack.main([])
    captured = capsys.readouterr()
    return code, captured.out + captured.err, os.environ[KEY_ENV]


def assert_secret(key: str, stack: FakeStack, output: str) -> None:
    raw = base64.urlsafe_b64decode(key + "=")
    assert len(raw) == 32
    assert raw != raw[:1] * 32  # what prod refuses (Q-436)
    assert key not in output
    for argv in stack.commands:
        assert not any(key in arg for arg in argv)


def test_Q_436_smoke_generates_a_key_and_never_prints_it(
    stack: FakeStack, capsys: pytest.CaptureFixture[str]
) -> None:
    code, output, key = run(capsys)
    assert code == 0, output
    assert_secret(key, stack, output)
    # A new one every time: 32 bytes of secrets, never a constant.
    assert len({smoke_stack.new_credential_key() for _ in range(20)}) == 20


def test_Q_436_failed_smoke_dumps_the_stack_without_the_key(
    stack: FakeStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.failing_commands["up"] = 1
    stack.states["backend"] = ("exited", "")

    code, output, key = run(capsys)

    assert code == 1
    assert "smoke failed [" in output
    assert stack.verbs[-1] == "down"
    assert_secret(key, stack, output)


def test_Q_436_bad_git_sha_starts_nothing_and_sets_no_key(
    stack: FakeStack, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GIT_SHA", "not-a-sha")

    assert smoke_stack.main([]) == 2
    assert stack.commands == []
    assert KEY_ENV not in os.environ


def test_Q_436_ci_override_takes_the_key_from_the_smoke() -> None:
    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!reset", lambda *_: None)
    text = (REPO_ROOT / "infra" / "docker-compose.ci.yml").read_text(encoding="utf-8")
    services = yaml.load(text, Loader=Loader)["services"]  # noqa: S506 - a SafeLoader subclass
    for name in ("backend", "worker", "beat"):
        env = services[name]["environment"]
        assert env["INTEGRATIONS_CREDENTIAL_KEYS"] == "smoke:${SMOKE_CREDENTIAL_KEY:-}"
        assert env["INTEGRATIONS_CREDENTIAL_ACTIVE_KEY"] == "smoke"
    # No pinned key left in the override (the 0x01 one of T-INT-06).
    assert "AQEBAQEB" not in text
