"""Routes of the integrations API, under ``/api/`` (``config.urls``), trailing slash (SPEC-00).

Every route is tenant-scoped (``X-Organization-Id``, design.md §6) and names the integration,
the link or the register with the ``uuid`` converter (design.md §7). The ``POST …/{action}/``
routes are mounted with ``as_view({"post": ...})``, not with ``@action`` (``tasks.md``, "Ajustes
al diseño"); see ``api/integration_actions.py``.
"""

from __future__ import annotations

from django.urls import URLPattern, URLResolver, path

from apps.integrations.api.branch_links import BranchLinkPosViewSet, BranchLinkViewSet
from apps.integrations.api.cash_registers import CashRegisterViewSet
from apps.integrations.api.integration_actions import IntegrationActionsViewSet
from apps.integrations.api.integration_lifecycle import IntegrationLifecycleViewSet
from apps.integrations.api.integrations import IntegrationViewSet
from apps.integrations.api.providers import ProviderCatalogViewSet

app_name = "integrations"

urlpatterns: list[URLPattern | URLResolver] = [
    # RF-INT-01, RNF-INT-07: the enabled providers and the fields each asks for; owner and admin.
    path(
        "integration-providers/",
        ProviderCatalogViewSet.as_view({"get": "list"}),
        name="integration-provider-list",
    ),
    # RF-INT-03, RN-INT-20: every role reads them; management only for owner and admin.
    # RF-INT-02: owner and admin create one, with its credentials tested before saving.
    path(
        "integrations/",
        IntegrationViewSet.as_view({"get": "list", "post": "create"}),
        name="integration-list",
    ),
    # RF-INT-04, Q-414 a): owner and admin edit the name and the configuration, not the environment.
    path(
        "integrations/<uuid:id>/",
        IntegrationViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="integration-detail",
    ),
    # RF-INT-07, RN-INT-11: what the integration's adapter declares; every role reads it.
    path(
        "integrations/<uuid:id>/capabilities/",
        IntegrationViewSet.as_view({"get": "capabilities"}),
        name="integration-capabilities",
    ),
    # RF-INT-05, RN-INT-10: the stored set tested on demand; owner and admin, throttled.
    path(
        "integrations/<uuid:id>/test-connection/",
        IntegrationActionsViewSet.as_view({"post": "test_connection"}),
        name="integration-test-connection",
    ),
    # RF-INT-04, RN-INT-22: a new credential set, tested before it replaces the stored one.
    path(
        "integrations/<uuid:id>/credentials/",
        IntegrationActionsViewSet.as_view({"put": "replace_credentials"}),
        name="integration-credentials",
    ),
    # RN-INT-23, Q-428: the Stores of the account at the provider, to import one; owner and admin.
    path(
        "integrations/<uuid:id>/provider-stores/",
        IntegrationActionsViewSet.as_view({"get": "provider_stores"}),
        name="integration-provider-stores",
    ),
    # RN-INT-27, RF-INT-14: a new webhook route key; the previous one stops routing.
    path(
        "integrations/<uuid:id>/webhook-key/regenerate/",
        IntegrationActionsViewSet.as_view({"post": "regenerate_webhook_key"}),
        name="integration-webhook-key-regenerate",
    ),
    # RF-INT-06, RN-INT-14, RN-INT-18, RN-INT-24: the lifecycle; owner and admin. No DELETE (405).
    path(
        "integrations/<uuid:id>/deactivate/",
        IntegrationLifecycleViewSet.as_view({"post": "deactivate"}),
        name="integration-deactivate",
    ),
    path(
        "integrations/<uuid:id>/reactivate/",
        IntegrationLifecycleViewSet.as_view({"post": "reactivate"}),
        name="integration-reactivate",
    ),
    path(
        "integrations/<uuid:id>/disconnect/",
        IntegrationLifecycleViewSet.as_view({"post": "disconnect"}),
        name="integration-disconnect",
    ),
    # RF-INT-10, RN-INT-25: the links Branch <-> integration; every role reads them.
    # RN-INT-23: owner and admin create one; creating or importing a Store calls the provider.
    path(
        "branch-links/",
        BranchLinkViewSet.as_view({"get": "list", "post": "create"}),
        name="branch-link-list",
    ),
    path(
        "branch-links/<uuid:id>/",
        BranchLinkViewSet.as_view({"get": "retrieve"}),
        name="branch-link-detail",
    ),
    # RN-INT-12: the POS of the link's Store at the provider, to import one; owner and admin.
    path(
        "branch-links/<uuid:id>/provider-pos/",
        BranchLinkPosViewSet.as_view({"get": "provider_pos"}),
        name="branch-link-provider-pos",
    ),
    # RN-INT-14, RN-INT-18, Q-429: the same link, inactive or back to active; owner and admin.
    path(
        "branch-links/<uuid:id>/deactivate/",
        BranchLinkViewSet.as_view({"post": "deactivate"}),
        name="branch-link-deactivate",
    ),
    path(
        "branch-links/<uuid:id>/reactivate/",
        BranchLinkViewSet.as_view({"post": "reactivate"}),
        name="branch-link-reactivate",
    ),
    # RF-INT-09, RN-INT-25, RN-INT-26: the registers, each with is_usable; every role reads them.
    # RN-INT-12: owner and admin create one; creating or importing a POS calls the provider.
    path(
        "cash-registers/",
        CashRegisterViewSet.as_view({"get": "list", "post": "create"}),
        name="cash-register-list",
    ),
    # RN-INT-25, Q-413 a): renaming keeps the provider's point of sale; owner and admin.
    path(
        "cash-registers/<uuid:id>/",
        CashRegisterViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="cash-register-detail",
    ),
    # RN-INT-18, Q-413 a): the same register, inactive or back to active; owner and admin.
    path(
        "cash-registers/<uuid:id>/deactivate/",
        CashRegisterViewSet.as_view({"post": "deactivate"}),
        name="cash-register-deactivate",
    ),
    path(
        "cash-registers/<uuid:id>/reactivate/",
        CashRegisterViewSet.as_view({"post": "reactivate"}),
        name="cash-register-reactivate",
    ),
]
