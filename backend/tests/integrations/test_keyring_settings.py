"""The keyring in the settings and at start-up (ADR-0003 §4, RNF-INT-02, Q-435; T-INT-06).

Starting Django with another settings module or environment runs in a subprocess (``run_django``):
``VALID_PROD_ENV`` carries a valid keyring and every value holds the word ``sentinel``, so a leak of
any of them shows in the output. ``python -c "django.setup()"`` is what gunicorn and Celery do
before anything else; ``manage.py check`` is any other command, ``migrate`` included.
"""

from __future__ import annotations

import base64
import secrets

import pytest
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from pydantic import SecretStr
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.integrations import checks
from apps.integrations.keyring import (
    TEST_KEYRING_ACTIVE_ID,
    TEST_KEYRING_KEY,
    TEST_KEYRING_TEXT,
    get_keyring,
)
from tests.config.test_AC_PLT_03_missing_required_var import PROD, VALID_PROD_ENV
from tests.config.test_AC_PLT_04_check_deploy import output_of
from tests.conftest import RunDjango

DEV = "config.settings.dev"
KEYS = "INTEGRATIONS_CREDENTIAL_KEYS"
ACTIVE = "INTEGRATIONS_CREDENTIAL_ACTIVE_KEY"
SETUP = ("-c", "import django; django.setup(); print('started')")
CHECK = ("manage.py", "check")
# Empty counts as unset, and overrides the keyring every subprocess gets (tests/conftest.py).
WITHOUT_KEYRING = {**VALID_PROD_ENV, KEYS: "", ACTIVE: ""}
TEST_KEY_TEXT = TEST_KEYRING_TEXT.partition(":")[2]
# A valid key whose text is the sentinel; the ids of the error cases do not carry it, so an error
# that names its id (as it should) is not mistaken for a leak.
SENTINEL_KEY = "sentinel" * 5 + "AAA"


def assert_refused(result: object, *fragments: str) -> None:
    out = output_of(result)  # type: ignore[arg-type]
    assert result.returncode != 0  # type: ignore[attr-defined]
    assert "django.core.exceptions.ImproperlyConfigured" in out
    assert f"{KEYS} / {ACTIVE}" in out
    for fragment in fragments:
        assert fragment in out
    assert "sentinel" not in out.lower()
    assert TEST_KEY_TEXT not in out


@pytest.mark.parametrize("settings_module", [PROD, DEV])
@pytest.mark.parametrize("argv", [SETUP, CHECK], ids=["setup", "manage-check"])
def test_RNF_INT_02_missing_keyring_does_not_start(
    run_django: RunDjango, settings_module: str, argv: tuple[str, ...]
) -> None:
    result = run_django(*argv, settings_module=settings_module, values=WITHOUT_KEYRING)

    assert_refused(result, "the keyring has no keys", "integrations_generate_key")


@pytest.mark.parametrize(
    ("keyring", "fragment"),
    [
        ({KEYS: "prod-1:sentinel!", ACTIVE: "prod-1"}, "key 'prod-1': it is not base64url"),
        ({KEYS: f"prod-1:{SENTINEL_KEY}", ACTIVE: "other"}, "'other' is not in the keyring"),
        ({KEYS: SENTINEL_KEY, ACTIVE: "prod-1"}, "entry 1: it is not id:key"),
    ],
    ids=["not-base64url", "active-missing", "no-id"],
)
def test_RNF_INT_02_invalid_keyring_does_not_start(
    run_django: RunDjango, keyring: dict[str, str], fragment: str
) -> None:
    result = run_django(*SETUP, settings_module=PROD, values={**WITHOUT_KEYRING, **keyring})

    assert_refused(result, fragment)


def repeated(byte: int) -> str:
    return base64.urlsafe_b64encode(bytes([byte]) * 32).decode().rstrip("=")


@pytest.mark.parametrize("byte", [0x00, 0x01, 0xFF])
@pytest.mark.parametrize("active", [True, False], ids=["active", "inactive"])
def test_Q_436_prod_rejects_a_key_of_one_repeated_byte(
    run_django: RunDjango, byte: int, active: bool
) -> None:
    weak = f"weak-{byte:02x}:{repeated(byte)}"
    keyring = (
        {KEYS: weak, ACTIVE: f"weak-{byte:02x}"}
        if active
        else {KEYS: f"prod-1:{SENTINEL_KEY},{weak}", ACTIVE: "prod-1"}
    )
    result = run_django(*SETUP, settings_module=PROD, values={**WITHOUT_KEYRING, **keyring})

    assert_refused(result, "a key made of one repeated byte is refused here (Q-436)")
    # Neither the key nor its id is named.
    assert repeated(byte) not in output_of(result)
    assert f"weak-{byte:02x}" not in output_of(result)


def test_Q_436_prod_accepts_a_random_key(run_django: RunDjango) -> None:
    key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
    keyring = {KEYS: f"prod-2:{key}", ACTIVE: "prod-2"}
    result = run_django(*SETUP, settings_module=PROD, values={**WITHOUT_KEYRING, **keyring})

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-1] == "started"
    assert key not in output_of(result)


@pytest.mark.parametrize("byte", [0x00, 0x01, 0xFF])
def test_Q_436_only_prod_refuses_a_repeated_byte(settings: SettingsWrapper, byte: int) -> None:
    config = apps.get_app_config("integrations")
    settings.INTEGRATIONS_CREDENTIAL_KEYS = SecretStr(f"weak:{repeated(byte)}")
    settings.INTEGRATIONS_CREDENTIAL_ACTIVE_KEY = SecretStr("weak")
    settings.INTEGRATIONS_REJECT_TEST_KEYRING = False
    config.ready()  # dev and test take it
    settings.INTEGRATIONS_REJECT_TEST_KEYRING = True
    with pytest.raises(ImproperlyConfigured, match="one repeated byte") as raised:
        config.ready()
    assert raised.value.__context__ is None
    assert repeated(byte) not in str(raised.value)


@pytest.mark.parametrize(
    "keyring",
    [
        {KEYS: TEST_KEYRING_TEXT, ACTIVE: TEST_KEYRING_ACTIVE_ID},
        # The test bytes under another id, next to a valid key that is the active one.
        {KEYS: f"prod-1:{SENTINEL_KEY},old:{TEST_KEY_TEXT}", ACTIVE: "prod-1"},
        # The reserved id with other bytes.
        {KEYS: f"prod-1:{SENTINEL_KEY},test:{'A' * 43}", ACTIVE: "prod-1"},
    ],
    ids=["test-keyring", "test-bytes-other-id", "test-id-other-bytes"],
)
def test_RNF_INT_02_prod_rejects_test_key_id_and_bytes(
    run_django: RunDjango, keyring: dict[str, str]
) -> None:
    result = run_django(*SETUP, settings_module=PROD, values={**WITHOUT_KEYRING, **keyring})

    assert_refused(result, "the synthetic keyring of the tests")


@pytest.mark.parametrize(
    ("settings_module", "keyring"),
    [
        (PROD, {}),
        # Dev may use the synthetic keyring; only prod refuses it.
        (DEV, {KEYS: TEST_KEYRING_TEXT, ACTIVE: TEST_KEYRING_ACTIVE_ID}),
    ],
    ids=["prod-valid", "dev-test-keyring"],
)
def test_RNF_INT_02_valid_keyring_starts(
    run_django: RunDjango, settings_module: str, keyring: dict[str, str]
) -> None:
    result = run_django(
        *SETUP, settings_module=settings_module, values={**VALID_PROD_ENV, **keyring}
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-1] == "started"


@pytest.mark.parametrize(
    "argv",
    [
        ("manage.py", checks.GENERATE_KEY_COMMAND),
        ("-m", "django", checks.GENERATE_KEY_COMMAND, "--no-color"),
    ],
    ids=["manage.py", "python-m-django"],
)
def test_Q_435_generate_key_starts_without_a_keyring(
    run_django: RunDjango, argv: tuple[str, ...]
) -> None:
    result = run_django(*argv, settings_module=PROD, values=WITHOUT_KEYRING)

    assert result.returncode == 0, result.stderr
    [key] = result.stdout.splitlines()
    assert len(base64.urlsafe_b64decode(key + "=")) == 32
    assert key not in result.stderr


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["manage.py", "integrations_generate_key"], True),
        (["/app/backend/manage.py", "integrations_generate_key", "--no-color"], True),
        (["/venv/bin/django-admin", "integrations_generate_key"], True),
        (["/usr/lib/python3/site-packages/django/__main__.py", "integrations_generate_key"], True),
        (["manage.py", "migrate"], False),
        (["manage.py", "check", "integrations_generate_key"], False),
        (["manage.py"], False),
        (["gunicorn", "integrations_generate_key"], False),
        (["celery", "integrations_generate_key"], False),
        (["/app/__main__.py", "integrations_generate_key"], False),
        (["-c", "integrations_generate_key"], False),
        ([], False),
    ],
)
def test_Q_435_only_the_generate_command_is_exempt(argv: list[str], expected: bool) -> None:
    assert checks.generating_a_key(argv) is expected


def test_RNF_INT_02_ready_refuses_in_process(settings: SettingsWrapper) -> None:
    config = apps.get_app_config("integrations")
    settings.INTEGRATIONS_CREDENTIAL_KEYS = SecretStr("")
    with pytest.raises(ImproperlyConfigured) as raised:
        config.ready()
    assert raised.value.__cause__ is None
    assert raised.value.__context__ is None

    settings.INTEGRATIONS_CREDENTIAL_KEYS = SecretStr(TEST_KEYRING_TEXT)
    settings.INTEGRATIONS_REJECT_TEST_KEYRING = True
    with pytest.raises(ImproperlyConfigured, match="synthetic keyring"):
        config.ready()
    settings.INTEGRATIONS_REJECT_TEST_KEYRING = False
    config.ready()


def test_RNF_INT_02_only_prod_refuses_the_test_keyring(run_django: RunDjango) -> None:
    from config.settings import base, dev, test

    assert (base.INTEGRATIONS_REJECT_TEST_KEYRING, dev.INTEGRATIONS_REJECT_TEST_KEYRING) == (
        False,
        False,
    )
    assert test.INTEGRATIONS_REJECT_TEST_KEYRING is False
    probe = "import django; from django.conf import settings; django.setup(); "
    probe += "print(settings.INTEGRATIONS_REJECT_TEST_KEYRING)"
    result = run_django("-c", probe, settings_module=PROD, values=VALID_PROD_ENV)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-1] == "True"


def test_RNF_INT_02_test_settings_use_the_fixed_keyring(settings: SettingsWrapper) -> None:
    keyring = get_keyring()

    assert keyring.active_id == TEST_KEYRING_ACTIVE_ID
    assert keyring.active_key() == TEST_KEYRING_KEY
    assert isinstance(settings.INTEGRATIONS_CREDENTIAL_KEYS, SecretStr)
    assert TEST_KEY_TEXT not in repr(settings.INTEGRATIONS_CREDENTIAL_KEYS)
    assert settings.INTEGRATIONS_REJECT_TEST_KEYRING is False
