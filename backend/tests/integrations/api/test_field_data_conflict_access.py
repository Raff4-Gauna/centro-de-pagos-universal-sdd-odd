"""What goes before ``409 field_data_outdated``: the role, the organization and the throttle.

design.md §12.4 ("Respuesta por HTTP"), continued from ``test_field_data_conflict_links.py`` (its
fixtures and helpers): the seven operations that answer the conflict check the role (``403``,
AC-INT-21) and the organization (``404``, AC-INT-16, C-02) before they build the provider's
context, so a caller without the role, or of another organization, never learns that the data of
an integration is outdated, nor that it exists; and the throttle of the connection test and of the
Store lookup counts a request that ended in the conflict (RNF-INT-08). In every refusal nothing is
decrypted, the adapter is never called and no ``field_data_outdated`` log is written. Values are
synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common.authz.roles import Role
from apps.identity.models import User
from apps.tenancy.models import Organization
from tests.integrations.api import test_field_data_conflict_integrations as base
from tests.integrations.api.test_field_data_conflict_integrations import (
    NAME,
    NEW_SET,
    OUTDATED,
    assert_conflict,
    disconnected,
    outdated,
    owner_of,
    probe,
    reactivate,
    replace,
    stores,
)
from tests.integrations.api.test_field_data_conflict_links import (
    create_link,
    create_register,
    link_body,
    link_with_store,
    pos,
    register_body,
)
from tests.integrations.api.test_webhook_key_regenerate import member
from tests.integrations.services.test_resolve_context import new_integration
from tests.integrations.test_branch_link_constraints import new_branch
from tests.tenancy.api.probe import new_org

pytestmark = pytest.mark.django_db

# The fixtures of the integrations' module.
outdated_registered = base.outdated_registered
opened = base.opened
org_a = base.org_a
no_cached_loggers = base.no_cached_loggers
recorded = base.recorded

Operation = Callable[[Client, User, Organization], Any]


def seven(active: Any, gone: Any, link: Any, branch_id: uuid.UUID) -> dict[str, Operation]:
    """The seven operations that answer ``409 field_data_outdated``, on these rows."""
    branch = SimpleNamespace(pk=branch_id)
    return {
        "test_connection": lambda c, u, o: probe(c, u, o, active),
        "replace_credentials": lambda c, u, o: replace(c, u, o, active),
        "reactivate": lambda c, u, o: reactivate(c, u, o, gone, {"credentials": dict(NEW_SET)}),
        "provider_stores": lambda c, u, o: stores(c, u, o, active),
        "provider_pos": lambda c, u, o: pos(c, u, o, link),
        "create_branch_link": lambda c, u, o: create_link(
            c, u, o, link_body(branch, active, "create")
        ),
        "create_cash_register": lambda c, u, o: create_register(
            c, u, o, register_body(link, "import")
        ),
    }


def outdated_scene(organization: Organization) -> dict[str, Operation]:
    """Every operation on outdated rows of ``organization``: as its owner each one is a ``409``."""
    active = outdated(new_integration(organization, NAME))
    gone = outdated(disconnected(organization))
    link = link_with_store(organization, active)
    return seven(active, gone, link, new_branch(organization, "Sur").pk)


def missing_scene() -> dict[str, Operation]:
    """The same operations on ids that exist nowhere."""
    nowhere = SimpleNamespace(pk=uuid.uuid4())
    link = SimpleNamespace(pk=uuid.uuid4(), branch_id=uuid.uuid4(), integration_id=uuid.uuid4())
    return seven(nowhere, nowhere, link, uuid.uuid4())


def problem_of(response: Any) -> dict[str, Any]:
    """The problem body, without what names the request (its ``request_id``)."""
    body = dict(response.json())
    body.pop("request_id")
    return body


def no_conflict_reached(logs: list[Any], opened: list[object]) -> None:
    assert [entry for entry in logs if entry["event"] == OUTDATED] == []
    assert (opened, base.calls()) == ([], [])


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_21_role_goes_before_field_data_outdated(
    client: Client, org_a: Organization, opened: list[object], role: Role
) -> None:
    operations = outdated_scene(org_a)
    user = member(org_a, role)

    with capture_logs() as logs:
        answers = {name: run(client, user, org_a) for name, run in operations.items()}

    assert {name: (a.status_code, a.json()["code"]) for name, a in answers.items()} == (
        dict.fromkeys(operations, (403, "forbidden"))
    )
    no_conflict_reached(logs, opened)


def test_AC_INT_16_other_organization_gets_404_not_field_data_outdated(
    client: Client, org_a: Organization, opened: list[object]
) -> None:
    """An outdated integration of A, asked from B: the ``404`` of one that does not exist."""
    operations = outdated_scene(org_a)
    org_b = new_org("B")
    stranger = owner_of(org_b)

    with capture_logs() as logs:
        answers = {name: run(client, stranger, org_b) for name, run in operations.items()}
        missing = {name: run(client, stranger, org_b) for name, run in missing_scene().items()}

    assert {name: (a.status_code, a.json()["code"]) for name, a in answers.items()} == (
        dict.fromkeys(operations, (404, "not_found"))
    )
    assert {name: problem_of(a) for name, a in answers.items()} == {
        name: problem_of(a) for name, a in missing.items()
    }
    no_conflict_reached(logs, opened)
    # As A's owner, the same operations are the conflict: the rows are outdated indeed.
    assert_conflict(operations["test_connection"](client, owner_of(org_a), org_a))


@pytest.mark.parametrize(
    ("setting", "route"),
    [
        ("INTEGRATIONS_CONNECTION_TEST_RATE", "test_connection"),
        ("INTEGRATIONS_PROVIDER_LOOKUP_RATE", "provider_stores"),
    ],
)
def test_RNF_INT_08_throttle_goes_before_field_data_outdated(
    client: Client,
    org_a: Organization,
    settings: SettingsWrapper,
    opened: list[object],
    setting: str,
    route: str,
) -> None:
    """The conflict spends the quota like any answer; past it, ``429`` and nothing resolved."""
    setattr(settings, setting, "1/min")
    run = outdated_scene(org_a)[route]
    user = owner_of(org_a)

    first = run(client, user, org_a)
    opened.clear()
    with capture_logs() as logs:
        throttled = run(client, user, org_a)

    assert_conflict(first)
    assert (throttled.status_code, throttled.json()["code"]) == (429, "throttled")
    assert int(throttled.headers["Retry-After"]) > 0
    no_conflict_reached(logs, opened)


__all__ = ["no_cached_loggers", "opened", "org_a", "outdated_registered", "recorded"]
