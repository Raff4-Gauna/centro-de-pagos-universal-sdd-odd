"""The answers with the webhook route key are ``Cache-Control: no-store`` (Q-449 a); T-INT-54).

Every route whose documented answer may carry ``webhook_route_key`` (RF-INT-14) has a case here:
``test_Q_449_every_route_with_the_key_has_a_case`` reads them from the generated contract, so a new
one without its case fails. The header goes with the route, not with the role: ``operator`` and
``viewer``, who get the summary without the key, get it too, and so does an error: the ``404``
of the action and the refusals before it (``401`` without a session, ``403`` of a ``viewer``
writing). Values are synthetic.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from typing import Any, NamedTuple

import pytest
from django.test import Client
from drf_spectacular.generators import SchemaGenerator

from apps.common.api.schema import PUBLIC_URLCONF
from apps.common.authz.roles import Role
from apps.tenancy.models import Organization
from tests.integrations.api.test_create_integration_api import body as new_body
from tests.integrations.api.test_create_integration_api import fake_enabled, org_a
from tests.integrations.api.test_reactivate_disconnected_api import BODY as NEW_CREDENTIALS
from tests.integrations.api.test_reactivate_disconnected_api import disconnected
from tests.integrations.api.test_webhook_key_regenerate import KEY_FIELD, member, no_cached_loggers
from tests.integrations.services.test_lifecycle_deactivate_reactivate import (
    INACTIVE,
    new_integration,
)
from tests.tenancy.api.probe import as_member

pytestmark = pytest.mark.django_db

__all__ = ["fake_enabled", "no_cached_loggers", "org_a"]

LIST = "/api/integrations/"
DETAIL = "/api/integrations/{id}/"


class Case(NamedTuple):
    method: str
    path: str
    body: dict[str, Any] | None = None
    state: dict[str, Any] | None = None  # None: a disconnected one, which takes a new set
    status: int = 200


CASES = {
    "list": Case("GET", LIST, state={}),
    "create": Case("POST", LIST, body=new_body(name="Cuenta nueva"), state={}, status=201),
    "retrieve": Case("GET", DETAIL, state={}),
    "update": Case("PATCH", DETAIL, body={"name": "Otro nombre"}, state={}),
    "replace_credentials": Case(
        "PUT", f"{DETAIL}credentials/", body=NEW_CREDENTIALS, state={"account": None}
    ),
    "deactivate": Case("POST", f"{DETAIL}deactivate/", state={}),
    "reactivate": Case("POST", f"{DETAIL}reactivate/", state=INACTIVE),
    "reactivate_disconnected": Case("POST", f"{DETAIL}reactivate/", body=NEW_CREDENTIALS),
    "disconnect": Case("POST", f"{DETAIL}disconnect/", state={}),
    "regenerate": Case("POST", f"{DETAIL}webhook-key/regenerate/", state={}),
}


def call(client: Client, organization: Organization, role: Role, case: Case, target: Any) -> Any:
    sent: dict[str, Any] = {}
    if case.body is not None:
        sent = {"data": json.dumps(case.body)}
        sent["content_type"] = "application/json"
    headers = as_member(member(organization, role), organization.id)
    return client.generic(case.method, case.path.format(id=target), headers=headers, **sent)


def target_of(organization: Organization, case: Case) -> uuid.UUID:
    if case.state is None:
        return disconnected(organization).pk
    return new_integration(organization, **case.state).pk


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_Q_449_answer_with_the_key_is_no_store(
    client: Client, org_a: Organization, case: Case
) -> None:
    response = call(client, org_a, Role.ADMIN, case, target_of(org_a, case))

    assert response.status_code == case.status, response.content
    assert f'"{KEY_FIELD}":' in response.content.decode()
    assert response["Cache-Control"] == "no-store"


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
@pytest.mark.parametrize("name", ["list", "retrieve"])
def test_Q_449_summary_without_the_key_is_no_store_too(
    client: Client, org_a: Organization, role: Role, name: str
) -> None:
    case = CASES[name]

    response = call(client, org_a, role, case, target_of(org_a, case))

    assert response.status_code == 200
    assert KEY_FIELD not in response.content.decode()
    assert response["Cache-Control"] == "no-store"


def test_Q_449_error_of_a_route_with_the_key_is_no_store(
    client: Client, org_a: Organization
) -> None:
    response = call(client, org_a, Role.ADMIN, CASES["retrieve"], uuid.uuid4())

    assert response.status_code == 404
    assert response["Cache-Control"] == "no-store"


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_Q_449_unauthenticated_401_is_no_store(
    client: Client, org_a: Organization, case: Case
) -> None:
    """A refusal before the action (authentication) carries the header too (review of #279)."""
    sent: dict[str, Any] = {}
    if case.body is not None:
        sent = {"data": json.dumps(case.body), "content_type": "application/json"}

    response = client.generic(case.method, case.path.format(id=target_of(org_a, case)), **sent)

    assert response.status_code == 401, response.content
    assert KEY_FIELD not in response.content.decode()
    assert response["Cache-Control"] == "no-store"


WRITES = [name for name, case in CASES.items() if case.method != "GET"]


@pytest.mark.parametrize("name", WRITES)
def test_Q_449_forbidden_403_is_no_store(client: Client, org_a: Organization, name: str) -> None:
    """A ``viewer`` writing is refused by the route's permission, before the action (#279)."""
    case = CASES[name]

    response = call(client, org_a, Role.VIEWER, case, target_of(org_a, case))

    assert response.status_code == 403, response.content
    assert KEY_FIELD not in response.content.decode()
    assert response["Cache-Control"] == "no-store"


# --- No route escapes ---


def carries_key(node: Any, components: dict[str, Any], seen: frozenset[str] = frozenset()) -> bool:
    """Whether a schema of the contract, or one it refers to, has the key as a property."""
    if isinstance(node, list):
        return any(carries_key(item, components, seen) for item in node)
    if not isinstance(node, dict):
        return False
    if KEY_FIELD in node.get("properties", {}):
        return True
    name = str(node.get("$ref", "")).rpartition("/")[2]
    if name and name not in seen:
        return carries_key(components[name], components, seen | {name})
    return any(carries_key(value, components, seen) for value in node.values())


def routes_with_the_key() -> Iterator[tuple[str, str]]:
    schema = SchemaGenerator(urlconf=PUBLIC_URLCONF).get_schema(request=None, public=True)
    components = schema["components"]["schemas"]
    for path, operations in schema["paths"].items():
        for method, operation in operations.items():
            if carries_key(operation.get("responses", {}), components):
                yield method.upper(), path


def test_Q_449_every_route_with_the_key_has_a_case() -> None:
    assert set(routes_with_the_key()) == {(case.method, case.path) for case in CASES.values()}
