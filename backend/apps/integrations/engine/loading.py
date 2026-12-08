"""Fills the registry of the process from settings (SPEC-03 design §3.8, RF-ENG-01, Q-318).

The only file of the engine that imports Django. ``INTEGRATIONS_PROVIDERS`` has the dotted path of
each adapter class: the engine never imports ``providers/`` itself.
"""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from apps.common import feature_flags
from apps.integrations.engine.errors import EngineConfigurationError
from apps.integrations.engine.registry import ProviderRegistry, replace_registry


def load_providers() -> None:
    """Register every adapter of the settings, or raise ``ImproperlyConfigured``.

    It runs in ``IntegrationsConfig.ready()``, so an error stops gunicorn, Celery and ``manage.py``.
    The registry of the process is replaced at the end: never by half of the list.
    """
    paths = settings.INTEGRATIONS_PROVIDERS
    if not isinstance(paths, tuple):  # ("path") without its comma is a str
        raise ImproperlyConfigured("INTEGRATIONS_PROVIDERS: must be a tuple of dotted paths")
    registry = ProviderRegistry()
    for path in paths:
        try:
            _register(registry, path)
        except Exception as error:  # importing the module may raise anything
            raise ImproperlyConfigured(
                f"INTEGRATIONS_PROVIDERS: {path}: {type(error).__name__}: {error}"
            ) from error
    replace_registry(registry)


def _register(registry: ProviderRegistry, path: str) -> None:
    adapter_cls = import_string(path)
    registry.register(adapter_cls)
    flag = f"INTEGRATIONS_PROVIDER_{adapter_cls.provider_code.upper()}"
    if flag not in feature_flags.REGISTRY:  # RN-ENG-10: on or off, but it must exist
        raise EngineConfigurationError(f"{flag} is not in the feature flag registry")
