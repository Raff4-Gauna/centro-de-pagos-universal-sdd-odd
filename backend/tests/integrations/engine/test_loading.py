"""``load_providers``: the registry of the process from settings (SPEC-03 design §3.8)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import LazySettings
from django.core.exceptions import ImproperlyConfigured

from apps.common import feature_flags
from apps.integrations import checks
from apps.integrations.engine import Capability, ProviderNotRegistered, get_registry, loading
from config.settings.env import load_feature_flags
from tests.fakes.engine import registry_override
from tests.integrations.engine.stubs import ChargeStub, StubAdapter


class OtherAdapter(StubAdapter):
    provider_code = "other"


class NoFlag(StubAdapter):
    provider_code = "no_flag"


class ChargesBlindly(ChargeStub):
    capabilities = frozenset({Capability.QR_PAYMENT})


STUB = "tests.integrations.engine.stubs.StubAdapter"
HERE = "tests.integrations.engine.test_loading"


@pytest.fixture(autouse=True)
def _registry_and_flags(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("STUB", "OTHER"):
        monkeypatch.setitem(feature_flags.REGISTRY, f"INTEGRATIONS_PROVIDER_{name}", "test")
    with registry_override():
        yield


def start_fails(settings: LazySettings, *paths: object) -> str:
    """The error that stops the app with those ``paths``; the registry in use stays the same."""
    before = get_registry()
    settings.INTEGRATIONS_PROVIDERS = paths
    with pytest.raises(ImproperlyConfigured) as caught:
        apps.get_app_config("integrations").ready()
    assert get_registry() is before
    assert before.codes() == frozenset()
    return str(caught.value)


def test_AC_ENG_29_providers_of_the_settings_are_registered(settings: LazySettings) -> None:
    settings.INTEGRATIONS_PROVIDERS = (STUB, f"{HERE}.OtherAdapter")
    for _ in range(2):  # loading again starts from scratch, it doesn't find duplicates
        apps.get_app_config("integrations").ready()
        assert get_registry().codes() == {"stub", "other"}
        assert get_registry().get("stub") is StubAdapter
        with pytest.raises(ProviderNotRegistered):
            get_registry().get("fake")
    settings.INTEGRATIONS_PROVIDERS = ()
    loading.load_providers()
    assert get_registry().codes() == frozenset()


def test_AC_ENG_29_adapter_without_flag_fails_start(settings: LazySettings) -> None:
    message = start_fails(settings, f"{HERE}.NoFlag")
    assert message == (
        f"INTEGRATIONS_PROVIDERS: {HERE}.NoFlag: EngineConfigurationError: "
        "INTEGRATIONS_PROVIDER_NO_FLAG is not in the feature flag registry"
    )


def test_AC_ENG_29_flag_may_be_off(settings: LazySettings) -> None:
    """Registered and off: whether it may be used is up to SPEC-04 (Q-422)."""
    settings.INTEGRATIONS_PROVIDERS = (STUB,)
    assert not feature_flags.is_enabled("INTEGRATIONS_PROVIDER_STUB")
    loading.load_providers()
    assert get_registry().codes() == {"stub"}


def test_AC_ENG_15_invalid_adapter_fails_start_naming_class(settings: LazySettings) -> None:
    message = start_fails(settings, f"{HERE}.ChargesBlindly")
    assert f"{HERE}.ChargesBlindly (stub): a charge capability requires payment_status" in message


def test_AC_ENG_01_duplicate_path_fails_start(settings: LazySettings) -> None:
    message = start_fails(settings, STUB, STUB)
    assert message.startswith(f"INTEGRATIONS_PROVIDERS: {STUB}: ")
    assert "provider_code 'stub' already registered" in message


@pytest.mark.parametrize(
    "path", ["nope", "nope.Adapter", f"{HERE}.Nope", f"{HERE}.STUB", f"{HERE}.Path", None]
)
def test_RF_ENG_01_bad_path_fails_start(settings: LazySettings, path: object) -> None:
    assert start_fails(settings, path).startswith(f"INTEGRATIONS_PROVIDERS: {path}: ")


@pytest.mark.parametrize("providers", [STUB, [STUB], None])
def test_RF_ENG_01_providers_must_be_a_tuple(settings: LazySettings, providers: object) -> None:
    settings.INTEGRATIONS_PROVIDERS = providers
    with pytest.raises(ImproperlyConfigured, match="must be a tuple of dotted paths"):
        loading.load_providers()


@pytest.mark.parametrize("code", ["FieldSchema(credentials=None)", "1 / 0", "def"])
def test_RF_ENG_01_module_that_fails_to_import_names_its_path(
    settings: LazySettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, code: str
) -> None:
    """A wrong schema fails here, before ``register`` can name the class."""
    source = f"from apps.integrations.engine import FieldSchema\n{code}\n"
    (tmp_path / "broken_provider.py").write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(tmp_path)
    message = start_fails(settings, "broken_provider.Adapter")
    assert message.startswith("INTEGRATIONS_PROVIDERS: broken_provider.Adapter: ")


def test_RF_ENG_01_registry_replaced_only_after_full_load(settings: LazySettings) -> None:
    settings.INTEGRATIONS_PROVIDERS = (f"{HERE}.OtherAdapter",)
    loading.load_providers()
    loaded = get_registry()
    settings.INTEGRATIONS_PROVIDERS = (STUB, f"{HERE}.NoFlag")
    with pytest.raises(ImproperlyConfigured):
        loading.load_providers()
    assert get_registry() is loaded
    assert loaded.codes() == {"other"}


def test_RF_ENG_01_ready_loads_providers_before_keyring(monkeypatch: pytest.MonkeyPatch) -> None:
    order: list[str] = []
    monkeypatch.setattr(loading, "load_providers", lambda: order.append("providers"))
    monkeypatch.setattr(checks, "require_keyring", lambda: order.append("keyring"))
    apps.get_app_config("integrations").ready()
    assert order == ["providers", "keyring"]
    monkeypatch.setattr(checks, "generating_a_key", lambda argv: True)
    apps.get_app_config("integrations").ready()  # only the keyring has an exception
    assert order == ["providers", "keyring", "providers"]


def test_RN_ENG_10_fake_flag_is_registered_and_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Off by default, whatever the environment of the suite has."""
    monkeypatch.delenv("FEATURE_INTEGRATIONS_PROVIDER_FAKE", raising=False)
    flags = load_feature_flags(feature_flags.REGISTRY)
    assert flags["INTEGRATIONS_PROVIDER_FAKE"] is False
