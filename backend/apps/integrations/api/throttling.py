"""The throttles of what calls the provider on demand (RNF-INT-08, design.md §6.3, Q-419, Q-444).

``ConnectionTestThrottle`` allows ``settings.INTEGRATIONS_CONNECTION_TEST_RATE`` (``6/min`` unless
the settings say otherwise, read on every request) per organization and integration: the key is
``organization_id:integration_id``, both ids and never a value of the request body. Excess is DRF's
``Throttled``: ``429 throttled`` with ``Retry-After`` (``apps/common/api/exceptions.py``).

It extends the platform's throttle for its fail-open on cache errors (D-06): with Redis down the
test goes through and ``throttle.cache_unavailable`` is logged. DRF checks permissions before
throttles, so the organization is already resolved when the key is built, and a caller refused
for its role, its organization or a suspension spends nobody's quota. Only the test on demand has
it: the test that runs on saving a set is limited by its own route (design.md §6.3).

``ProviderLookupThrottle`` (Q-444 a)) is the same limit with a counter of its own for the lists of
the provider: ``settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE`` (``30/min``), shared by every route
that uses it. It counts in ``view.integration_id()``: that of the URL in ``provider-stores``; a
route on a link (``provider-pos``, T-INT-40) answers there the integration of its link.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, cast

from django.conf import settings

from apps.common.api.throttling import HubAnonRateThrottle
from apps.tenancy.api.permissions import tenant_of

if TYPE_CHECKING:
    import uuid

    from rest_framework.request import Request
    from rest_framework.views import APIView


class ConnectionTestThrottle(HubAnonRateThrottle):
    scope = "integration_connection_test"

    def __init__(self) -> None:
        # Read per request, as the platform's: a test or a settings change needs no re-import.
        self.rate = settings.INTEGRATIONS_CONNECTION_TEST_RATE
        super().__init__()

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        integration_id = view.kwargs.get("id") if hasattr(view, "kwargs") else None
        if integration_id is None:  # a route without the integration: nothing to count
            return None
        ident = f"{tenant_of(request).organization_id}:{integration_id}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class NamesIntegration(Protocol):
    """A view that says which integration its request calls the provider for."""

    def integration_id(self) -> uuid.UUID: ...


class ProviderLookupThrottle(HubAnonRateThrottle):
    scope = "integration_provider_lookup"

    def __init__(self) -> None:
        self.rate = settings.INTEGRATIONS_PROVIDER_LOOKUP_RATE
        super().__init__()

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        integration_id = cast("NamesIntegration", view).integration_id()
        ident = f"{tenant_of(request).organization_id}:{integration_id}"
        return self.cache_format % {"scope": self.scope, "ident": ident}
