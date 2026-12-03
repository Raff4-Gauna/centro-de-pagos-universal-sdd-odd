"""Routes of the integrations API, under ``/api/`` (``config.urls``), trailing slash (SPEC-00).

Every route is tenant-scoped (``X-Organization-Id``, design.md §6) and names the integration with
the ``uuid`` converter (design.md §7). The ``POST …/{action}/`` routes are mounted with
``as_view({"post": ...})``, not with ``@action`` (``tasks.md``, "Ajustes al diseño"); see
``api/integration_actions.py``.
"""

from __future__ import annotations

from django.urls import URLPattern, URLResolver, path

from apps.integrations.api.integration_actions import IntegrationActionsViewSet

app_name = "integrations"

urlpatterns: list[URLPattern | URLResolver] = [
    # RN-INT-27, RF-INT-14: a new webhook route key; the previous one stops routing.
    path(
        "integrations/<uuid:id>/webhook-key/regenerate/",
        IntegrationActionsViewSet.as_view({"post": "regenerate_webhook_key"}),
        name="integration-webhook-key-regenerate",
    ),
]
