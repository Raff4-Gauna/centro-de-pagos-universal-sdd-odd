"""SPEC-04's routes are all in the cross-tenant suite, each with its case (T-INT-42; RNF-INT-05).

``test_routes.py`` and ``test_action_kinds.py`` attack every route of the Hub with the harness; this
module adds what only SPEC-04 can say. The parameters are the routes the walker finds, never a list;
``DESIGN_6_1`` is the table of design.md §6.1, copied on purpose: a route added, dropped or moved to
another action of the matrix takes changing the table and this copy too (AC-INT-24).

In every refusal the provider is not called either: a Store or a POS created there is an effect that
no row of the Hub shows (AC-INT-10, AC-INT-12, AC-INT-17, AC-INT-20). And every write emits its
event (AC-INT-23); each action on its own is in ``tests/integrations/test_audit_triggers.py``.
"""

from __future__ import annotations

import json

import pytest
from django.test import Client

from apps.common.audit.port import AuditActor, AuditActorKind
from apps.common.authz.actions import ActionKind
from apps.identity.models import User
from apps.integrations.domain.audit_events import ENTITY_KEYS
from apps.integrations.domain.audit_events import IntegrationsAuditAction as Event
from apps.integrations.domain.permissions import IntegrationsAction as A
from apps.integrations.providers.fake.world import world as fake_world
from tests.cross_tenant.cases.integrations import token_of
from tests.cross_tenant.classifier import Endpoint, Route
from tests.cross_tenant.harness import (
    World,
    check_operator,
    check_suspended,
    is_problem,
    own_request,
    recording_sink,
    send,
    spec_of,
)
from tests.cross_tenant.test_routes import ENDPOINTS, REGISTRY, ROUTES, by_label, case_of
from tests.cross_tenant.urls import SUITE_URLCONF

pytestmark = pytest.mark.urls(SUITE_URLCONF)

INTEGRATION = "api/integrations/<uuid:id>/"
LINK = "api/branch-links/<uuid:id>/"
REGISTER = "api/cash-registers/<uuid:id>/"
DESIGN_6_1: dict[tuple[str, str], A] = {
    ("GET", "api/integration-providers/"): A.PROVIDER_LIST,
    ("GET", "api/integrations/"): A.INTEGRATION_READ,
    ("POST", "api/integrations/"): A.INTEGRATION_CREATE,
    ("GET", INTEGRATION): A.INTEGRATION_READ,
    ("PATCH", INTEGRATION): A.INTEGRATION_UPDATE,
    ("PUT", f"{INTEGRATION}credentials/"): A.INTEGRATION_REPLACE_CREDENTIALS,
    ("POST", f"{INTEGRATION}test-connection/"): A.INTEGRATION_TEST_CONNECTION,
    ("POST", f"{INTEGRATION}deactivate/"): A.INTEGRATION_DEACTIVATE,
    ("POST", f"{INTEGRATION}reactivate/"): A.INTEGRATION_REACTIVATE,
    ("POST", f"{INTEGRATION}disconnect/"): A.INTEGRATION_DISCONNECT,
    ("POST", f"{INTEGRATION}webhook-key/regenerate/"): A.INTEGRATION_REGENERATE_WEBHOOK_KEY,
    ("GET", f"{INTEGRATION}capabilities/"): A.INTEGRATION_CAPABILITIES,
    ("GET", f"{INTEGRATION}provider-stores/"): A.INTEGRATION_PROVIDER_LOOKUP,
    ("GET", "api/branch-links/"): A.BRANCH_LINK_READ,
    ("POST", "api/branch-links/"): A.BRANCH_LINK_CREATE,
    ("GET", LINK): A.BRANCH_LINK_READ,
    ("POST", f"{LINK}deactivate/"): A.BRANCH_LINK_DEACTIVATE,
    ("POST", f"{LINK}reactivate/"): A.BRANCH_LINK_REACTIVATE,
    ("GET", f"{LINK}provider-pos/"): A.INTEGRATION_PROVIDER_LOOKUP,
    ("GET", "api/cash-registers/"): A.CASH_REGISTER_READ,
    ("POST", "api/cash-registers/"): A.CASH_REGISTER_CREATE,
    ("GET", REGISTER): A.CASH_REGISTER_READ,
    ("PATCH", REGISTER): A.CASH_REGISTER_UPDATE,
    ("POST", f"{REGISTER}deactivate/"): A.CASH_REGISTER_DEACTIVATE,
    ("POST", f"{REGISTER}reactivate/"): A.CASH_REGISTER_REACTIVATE,
}
# Their request has no id: there is nothing of another organization to name.
NAMES_NOTHING = {
    ("GET", "api/integration-providers/"),
    ("GET", "api/integrations/"),
    ("POST", "api/integrations/"),
}
# The event of each write of the matrix (RNF-INT-03).
EXPECTED_EVENT: dict[A, Event] = {
    A.INTEGRATION_CREATE: Event.INTEGRATION_CREATED,
    A.INTEGRATION_UPDATE: Event.INTEGRATION_UPDATED,
    A.INTEGRATION_REPLACE_CREDENTIALS: Event.INTEGRATION_CREDENTIALS_REPLACED,
    # The seed's integration is ``unverified``: its first test changes the state (Q-419 a)).
    A.INTEGRATION_TEST_CONNECTION: Event.INTEGRATION_CONNECTION_STATUS_CHANGED,
    A.INTEGRATION_DEACTIVATE: Event.INTEGRATION_DEACTIVATED,
    A.INTEGRATION_REACTIVATE: Event.INTEGRATION_REACTIVATED,
    A.INTEGRATION_DISCONNECT: Event.INTEGRATION_DISCONNECTED,
    A.INTEGRATION_REGENERATE_WEBHOOK_KEY: Event.INTEGRATION_WEBHOOK_KEY_REGENERATED,
    A.BRANCH_LINK_CREATE: Event.BRANCH_LINK_CREATED,
    A.BRANCH_LINK_DEACTIVATE: Event.BRANCH_LINK_DEACTIVATED,
    A.BRANCH_LINK_REACTIVATE: Event.BRANCH_LINK_REACTIVATED,
    A.CASH_REGISTER_CREATE: Event.CASH_REGISTER_CREATED,
    A.CASH_REGISTER_UPDATE: Event.CASH_REGISTER_UPDATED,
    A.CASH_REGISTER_DEACTIVATE: Event.CASH_REGISTER_DEACTIVATED,
    A.CASH_REGISTER_REACTIVATE: Event.CASH_REGISTER_REACTIVATED,
}


def is_ours(route: Route) -> bool:
    """By the module of the view or by the URL: either alone could hide a misplaced route."""
    view = route.view_class or route.callback
    prefixes = ("api/integration", "api/branch-links", "api/cash-registers")
    return view.__module__.startswith("apps.integrations.") or route.route.startswith(prefixes)


OURS = {route.route for route in ROUTES if is_ours(route)}
MODULE = [endpoint for endpoint in ENDPOINTS if endpoint.route in OURS]
WRITES = [endpoint for endpoint in MODULE if endpoint.method != "GET"]


def key_of(endpoint: Endpoint) -> tuple[str, str]:
    return endpoint.method, endpoint.route


def action_of(endpoint: Endpoint) -> A:
    spec = spec_of(endpoint)
    assert spec is not None, f"{endpoint.label}: its action has no ActionSpec"
    return A(spec.name)


# --- AC-INT-24 -----------------------------------------------------------------------------------


def test_AC_INT_24_every_route_has_case() -> None:
    assert {key_of(endpoint): action_of(endpoint) for endpoint in MODULE} == DESIGN_6_1
    assert {route for _, route in DESIGN_6_1} == OURS  # none that is not a TenantViewSet
    covered = [(case.method, case.route) for case in REGISTRY.cases if case.route in OURS]
    assert sorted(covered) == sorted(DESIGN_6_1)  # one each, and none left over
    assert [exempt.route for exempt in REGISTRY.exemptions if exempt.route in OURS] == []


def test_AC_INT_24_every_action_of_the_matrix_has_its_route() -> None:
    """``integration.read_detail`` is what a representation shows, not a route (design.md §6.5)."""
    assert {action_of(endpoint) for endpoint in MODULE} == set(A) - {A.INTEGRATION_READ_DETAIL}


def test_AC_INT_17_only_the_reads_are_allowed_when_suspended() -> None:
    """A write declared ``READ`` or ``REDUCE_ACCESS`` would pass the guard of a suspended one."""
    kinds = {key_of(endpoint): spec.kind for endpoint in MODULE if (spec := spec_of(endpoint))}

    assert kinds == {
        (method, route): ActionKind.READ if method == "GET" else ActionKind.WRITE
        for method, route in DESIGN_6_1
    }


# --- The refusals, without reaching the provider -------------------------------------------------


@pytest.fixture
def silent_provider(world: World) -> None:
    """The seeds used the fake: from here on every call is of the request under test."""
    fake_world.operations.clear()


@pytest.mark.usefixtures("silent_provider")
@pytest.mark.parametrize("endpoint", by_label(MODULE))
def test_AC_INT_10_AC_INT_20_objects_of_another_organization_are_404(
    xt_client: Client, world: World, endpoint: Endpoint
) -> None:
    """B's ids in the path, the query or the body, with A active."""
    case = case_of(endpoint)
    body = case.body(world.org_b) if case.body is not None else None
    sent = case.path(world.org_b) + json.dumps(body)
    named = any(found in sent for found in world.ids_of(world.org_b))
    assert named is (key_of(endpoint) not in NAMES_NOTHING)
    if not named:
        return  # AC-INT-10's list without B's is ``test_routes.py`` (the marks of B)
    before = world.snapshot(world.org_a), world.snapshot(world.org_b)
    recording_sink().clear()

    headers = world.headers(world.member, world.org_a.id)
    response = send(xt_client, endpoint.method, case.path(world.org_b), headers, body)

    assert is_problem(response, 404, "not_found"), response.content
    assert (world.snapshot(world.org_a), world.snapshot(world.org_b)) == before
    assert recording_sink().events == []
    assert fake_world.operations == []


@pytest.mark.usefixtures("silent_provider")
@pytest.mark.parametrize("endpoint", by_label(MODULE))
def test_AC_INT_12_every_route_404_without_membership(
    xt_client: Client, world: World, endpoint: Endpoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``User`` has no such flags (Q-228): set as if it did, as ``test_routes.py`` does."""
    monkeypatch.setattr(User, "is_superuser", True, raising=False)
    monkeypatch.setattr(User, "is_staff", True, raising=False)

    assert check_operator(xt_client, world, endpoint, case_of(endpoint)) == []
    assert fake_world.operations == []


@pytest.mark.usefixtures("silent_provider")
@pytest.mark.parametrize("endpoint", by_label(WRITES))
def test_AC_INT_17_every_write_rejected_when_suspended(
    xt_client: Client, world: World, endpoint: Endpoint
) -> None:
    assert check_suspended(xt_client, world, endpoint, case_of(endpoint)) == []
    assert fake_world.operations == []


# --- AC-INT-23 -----------------------------------------------------------------------------------


def test_AC_INT_23_every_write_action_names_its_event() -> None:
    assert set(EXPECTED_EVENT) == {action_of(endpoint) for endpoint in WRITES}


@pytest.mark.parametrize("endpoint", by_label(WRITES))
def test_AC_INT_23_every_write_route_emits_its_event(
    xt_client: Client, world: World, endpoint: Endpoint
) -> None:
    expected = EXPECTED_EVENT[action_of(endpoint)]

    response, events, leaked = own_request(xt_client, world, endpoint, case_of(endpoint))

    assert leaked == []
    assert 200 <= response.status_code < 300, response.content
    found = [event for event in events if event.action == expected]
    assert len(found) == 1, f"{endpoint.label} emitted {[event.action for event in events]}"
    member = AuditActor(kind=AuditActorKind.USER, id=world.member.pk)
    for event in events:
        assert (event.organization_id, event.actor) == (world.org_a.id, member)
        named = {str(event.metadata[key]) for key in ENTITY_KEYS & event.metadata.keys()}
        assert named, f"{event.action} names no integration, link nor register"
        assert named <= world.ids_of(world.org_a)
        assert token_of(world.org_a) not in repr(event.metadata)
