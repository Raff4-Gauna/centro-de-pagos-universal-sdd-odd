"""No authorization nor OAuth callback route of a provider exists (AC-INT-22, RN-INT-16; T-INT-13).

In the MVP the credentials are loaded by hand: there is no OAuth flow nor token renewal (Q-014,
Q-409). The test walks the resolver of the public URLconf (``config.urls``, prod's), not a list, so
a route added by any module is seen; every one of SPEC-04's has to be among them (T-INT-42).
``/dev-oidc/*`` is SPEC-01's fake login provider, mounted only in dev (``config.urls_dev``, Q-122):
it never exists in prod and is not a provider's.
"""

from __future__ import annotations

import re

import pytest

from apps.integrations.api.urls import urlpatterns
from tests.cross_tenant.classifier import walk

PUBLIC_URLCONF = "config.urls"
# A segment that names an OAuth flow, its authorization step or its callback.
OAUTH_ROUTE = re.compile(r"oauth|authori[sz]e|authorization|callback|redirect[-_]?uri", re.I)


def oauth_routes(routes: list[str]) -> list[str]:
    return [route for route in routes if OAUTH_ROUTE.search(route)]


def test_AC_INT_22_no_oauth_routes() -> None:
    routes = [route.route for route in walk(PUBLIC_URLCONF)]

    assert {f"api/{pattern.pattern}" for pattern in urlpatterns} <= set(routes)  # it is looking
    assert "api/integrations/<uuid:id>/webhook-key/regenerate/" in routes
    assert oauth_routes(routes) == []


@pytest.mark.parametrize(
    "route",
    [
        "api/integrations/oauth/start/",
        "api/integrations/<uuid:id>/authorize/",
        "api/integration-providers/mercadopago/callback/",
        "api/oauth2/authorization/",
        "api/integrations/<uuid:id>/redirect_uri/",
    ],
)
def test_AC_INT_22_the_check_catches_an_oauth_route(route: str) -> None:
    assert oauth_routes(["healthz", route]) == [route]
