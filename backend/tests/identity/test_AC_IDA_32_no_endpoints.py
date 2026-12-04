"""AC-IDA-32, SPEC-01's part (RN-IDA-23, Q-106, Q-116): no HTTP way to provision or deactivate.

Creating organizations and owners and deactivating or reactivating users are management commands
only (``deactivate_user``, ``reactivate_user``; the bootstrap is ``T-TEN-18``'s, with its own test).
Here: the published contract and every route of the public URLconf, whatever the schema shows, have
no operation for either; and Django's admin is not installed, so it cannot answer in prod.

The rule on organizations leaves room for what SPEC-02 publishes (design.md §6 of 02): reading them
and ``PATCH /api/organizations/current/``, never ``POST``, ``PUT`` or ``DELETE`` (AC-TEN-21/29).
So does the one on segments: some resources are deactivated and reactivated by HTTP, and their
state is not a user's: a branch of SPEC-02 (``/api/branches/{id}/deactivate/``, ``.../reactivate/``,
RN-TEN-19) and SPEC-04's links, registers and integrations (``/api/branch-links/…``,
``/api/cash-registers/…``, ``/api/integrations/…``; owner's decision of 2026-12-04, T-INT-17).
Under those resources, read as the first segment of the raw route (before splitting on ``-``),
only those two words are allowed; every other one is still refused, and so is any of them
anywhere else (``/api/users/{id}/deactivate/``).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import yaml
from django.conf import settings
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

from tests.config.test_AC_PLT_03_missing_required_var import PROD, VALID_PROD_ENV
from tests.conftest import RunDjango
from tests.contract.test_AC_PLT_23_openapi_up_to_date import CONTRACT

# Path segments that would name a user-status or provisioning endpoint.
FORBIDDEN_SEGMENTS = frozenset(
    {
        "activate",
        "admin",
        "bootstrap",
        "deactivate",
        "disable",
        "enable",
        "owner",
        "owners",
        "reactivate",
        "user",
        "users",
    }
)
ORGANIZATIONS = "/api/organizations"
# The resources whose state is not a user's: SPEC-02's branches (RN-TEN-19) and SPEC-04's links,
# registers and integrations (design.md §6.1 of 04).
STATE_RESOURCES = frozenset({"branches", "branch-links", "cash-registers", "integrations"})
STATE_SEGMENTS = frozenset({"deactivate", "reactivate"})
ORGANIZATION_METHODS = frozenset({"get", "head", "options", "patch"})
WRITE_METHODS = frozenset({"post", "put", "patch", "delete"})

_PROD_PROBE = """
import django
from django.conf import settings
from django.urls import Resolver404, resolve
django.setup()
answered = []
for path in ("/admin/", "/admin/login/"):
    try:
        resolve(path)
        answered.append(path)
    except Resolver404:
        pass
admin = [app for app in settings.INSTALLED_APPS if app.startswith("django.contrib.admin")]
print(settings.ROOT_URLCONF, answered, admin)
"""


def contract_paths() -> dict[str, dict[str, Any]]:
    paths: dict[str, dict[str, Any]] = yaml.safe_load(CONTRACT.read_bytes())["paths"]
    return paths


def segments(route: str) -> set[str]:
    return {part.strip("{}<>").lower() for part in route.replace("-", "/").split("/") if part}


def forbidden_segments(route: str) -> set[str]:
    found = segments(route) & FORBIDDEN_SEGMENTS
    if resource_of(route) in STATE_RESOURCES:
        found -= STATE_SEGMENTS
    return found


def resource_of(route: str) -> str:
    """The first segment after ``api``, as written: ``branch-links``, not ``branch`` + ``links``."""
    parts = [part.lower() for part in route.split("/") if part]
    if parts and parts[0] == "api":
        parts = parts[1:]
    return parts[0] if parts else ""


def public_routes(
    patterns: list[URLPattern | URLResolver] | None = None, prefix: str = ""
) -> Iterator[str]:
    """Every route of ``config.urls``, the prod URLconf, including any the schema leaves out."""
    for pattern in patterns if patterns is not None else get_resolver("config.urls").url_patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            yield from public_routes(pattern.url_patterns, route)
        else:
            yield route


def test_AC_IDA_32_schema_has_no_provisioning_endpoints() -> None:
    paths = contract_paths()
    assert paths, "the contract publishes no path"

    for path, operations in paths.items():
        methods = {method for method in operations if method != "parameters"}
        assert not forbidden_segments(path), path
        if path.startswith(ORGANIZATIONS):
            assert methods <= ORGANIZATION_METHODS, path
        # No write takes a user's id: nobody edits another person by HTTP.
        if "user_id" in segments(path):
            assert not methods & WRITE_METHODS, path


def test_AC_IDA_32_no_public_route_provisions_or_deactivates() -> None:
    routes = list(public_routes())
    assert "api/me/" in routes

    for route in routes:
        assert not forbidden_segments(route), route


@pytest.mark.urls("config.urls")
def test_AC_IDA_32_admin_does_not_answer(client: Client) -> None:
    assert not [app for app in settings.INSTALLED_APPS if app.startswith("django.contrib.admin")]
    for path in ("/admin/", "/admin/login/"):
        assert client.get(path).status_code == 404
        assert client.post(path).status_code == 404


def test_AC_IDA_32_admin_absent_under_prod_settings(run_django: RunDjango) -> None:
    result = run_django("-c", _PROD_PROBE, settings_module=PROD, values=VALID_PROD_ENV)

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-1] == "config.urls [] []"


@pytest.mark.parametrize(
    ("route", "found"),
    [
        ("/api/branches/{id}/deactivate/", set()),
        ("api/branches/<str:id>/reactivate/", set()),
        ("/api/branches/{id}/users/", {"users"}),
        ("/api/users/{id}/deactivate/", {"users", "deactivate"}),
        ("/api/branch-links/{id}/deactivate/", set()),
        ("/api/branch-links/{id}/reactivate/", set()),
        ("/api/branch-links/{id}/users/", {"users"}),
        ("api/users/<uuid:id>/deactivate/", {"users", "deactivate"}),
    ],
)
def test_AC_IDA_32_only_a_branch_may_be_deactivated(route: str, found: set[str]) -> None:
    assert forbidden_segments(route) == found
