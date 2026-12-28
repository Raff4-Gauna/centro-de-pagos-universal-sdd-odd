"""AC-PLT-35 on SPEC-02's writes: finding 8 of ``specs/02-tenancy-rbac/verification.md §7``.

A field that an operation doesn't take comes back as ``unknown_field`` with its key, and DRF's
message for a ``role`` outside the choices repeats the value. With a lone surrogate (U+D800 to
U+DFFF), escaped in the JSON, those ``400`` couldn't be written in UTF-8 and came out ``500``; now
each one comes out as U+FFFD (T-PLT-43, Q-066 of SPEC-00).
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client

from apps.common.api.problems import PROBLEM_CONTENT_TYPE
from apps.common.authz.roles import Role
from apps.common.tenancy.current import tenant_scope
from apps.tenancy.models import Branch
from apps.tenancy.services.fields import UNKNOWN_FIELD
from tests.tenancy.api.probe import (
    add_member,
    as_member,
    bearer_of,
    new_org,
    new_user,
    platform_ctx,
)
from tests.tenancy.invitation_setup import issue

pytestmark = pytest.mark.django_db

LONE_KEY = "nota\ud800"
SHOWN_KEY = "nota\ufffd"
LONE_ROLE = "ad\ud800min"
SHOWN_ROLE = "ad\ufffdmin"

# The 11 writes of SPEC-02 that read a body: method, path, caller and the rest of a valid body.
WRITES = [
    ("post", "/api/branches/", "owner", {"name": "Centro"}),
    ("patch", "/api/branches/{branch}/", "owner", {}),
    ("patch", "/api/organizations/current/", "owner", {}),
    ("post", "/api/invitations/", "owner", {"email": "nueva@dominio.com", "role": "operator"}),
    ("post", "/api/invitations/{invitation}/resend/", "owner", {}),
    ("post", "/api/invitations/{invitation}/revoke/", "owner", {}),
    ("post", "/api/invitations/accept/", "outsider", {}),
    ("post", "/api/invitations/{invitation}/accept/", "outsider", {}),
    ("patch", "/api/memberships/{membership}/", "owner", {}),
    ("delete", "/api/memberships/{membership}/", "owner", {}),
    ("post", "/api/memberships/me/leave/", "owner", {}),
]


@pytest.fixture
def world() -> dict[str, Any]:
    """An organization with an owner, a viewer, a branch and an invitation; and an outsider."""
    org = new_org("A")
    owner = new_user("owner-A")
    add_member(org, owner, Role.OWNER)
    viewer = add_member(org, new_user("viewer-A"), Role.VIEWER)
    ctx = platform_ctx(org)
    with tenant_scope(ctx):
        branch = Branch.objects.for_tenant(ctx).create(name="Sucursal 1")
    invitation, _token = issue(org)
    return {
        "owner": as_member(owner, org.id),
        "outsider": bearer_of(new_user("outsider")),
        "ids": {"branch": branch.id, "invitation": invitation.id, "membership": viewer.id},
    }


def errors_of(response: Any) -> list[dict[str, str]]:
    assert response.status_code == 400
    assert response["Content-Type"] == PROBLEM_CONTENT_TYPE
    problem = response.json()
    assert problem["code"] == "validation_error"
    errors: list[dict[str, str]] = problem["errors"]
    return errors


def send(
    client: Client, method: str, path: str, headers: dict[str, str], body: dict[str, Any]
) -> Any:
    call = getattr(client, method)
    return call(path, data=json.dumps(body), content_type="application/json", headers=headers)


@pytest.mark.parametrize(
    ("method", "path", "caller", "rest"),
    WRITES,
    ids=[f"{method}:{path}" for method, path, _caller, _rest in WRITES],
)
def test_AC_PLT_35_tenancy_unknown_key_is_400(
    client: Client,
    world: dict[str, Any],
    method: str,
    path: str,
    caller: str,
    rest: dict[str, Any],
) -> None:
    response = send(
        client, method, path.format(**world["ids"]), world[caller], {**rest, LONE_KEY: 1}
    )

    unknown = [error for error in errors_of(response) if error["code"] == UNKNOWN_FIELD]
    assert [error["field"] for error in unknown] == [SHOWN_KEY]


@pytest.mark.parametrize(
    ("method", "path", "rest"),
    [
        ("post", "/api/invitations/", {"email": "nueva@dominio.com"}),
        ("patch", "/api/memberships/{membership}/", {}),
    ],
    ids=["create_invitation", "change_role"],
)
def test_AC_PLT_35_tenancy_role_is_400(
    client: Client, world: dict[str, Any], method: str, path: str, rest: dict[str, Any]
) -> None:
    response = send(
        client, method, path.format(**world["ids"]), world["owner"], {**rest, "role": LONE_ROLE}
    )

    (error,) = errors_of(response)
    assert (error["field"], error["code"]) == ("role", "invalid_choice")
    assert SHOWN_ROLE in error["message"]
    assert LONE_ROLE not in error["message"]
