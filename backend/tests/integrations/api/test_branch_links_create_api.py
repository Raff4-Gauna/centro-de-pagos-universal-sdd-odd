"""``POST /api/branch-links/`` (RF-INT-10, RN-INT-23, design.md §4.6, §6.1; T-INT-38).

The route of ``services/create_branch_link.py``, whose rules are tested there. Here, what the API
adds: ``201`` with the representation every role reads; the strict body (``unknown_field``, ids
that are not a UUID); each refusal as its ``application/problem+json`` (design.md §6.2), the
``503`` with ``Retry-After``; AC-INT-34, a ``Branch`` or an integration of another organization is
the ``404`` of one that does not exist; AC-INT-21, ``operator`` and ``viewer`` get ``403``;
AC-INT-17, a suspended organization gets ``409``. Nothing is saved nor audited in a refusal, and
the provider is called only when the test says so. Values are synthetic.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.test import Client
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.engine import (
    ErrorReason,
    IntegrationError,
    Operation,
    ProviderAuthError,
    ProviderRateLimited,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.models import BranchLink
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.integrations.api.test_webhook_key_regenerate import member, no_cached_loggers, recorded
from tests.integrations.services.test_create_branch_link import (
    BY_HAND,
    DATA,
    NAME,
    PLACE,
    calls,
    fake_registered,
    provider_for,
    provider_store,
)
from tests.integrations.services.test_create_branch_link_activity import (
    Change,
    deactivate_branch,
    deactivate_integration,
)
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import insert, link_count, new_branch
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

URL = "/api/branch-links/"
ENSURE, LIST = Operation.ENSURE_STORE, Operation.LIST_STORES


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def post(client: Client, user: User, organization_id: uuid.UUID, payload: Any) -> Any:
    headers = as_member(user, organization_id)
    return client.post(URL, data=payload, content_type="application/json", headers=headers)


def body_for(branch: Any, integration: Any, mode: str = "create", **fields: Any) -> dict[str, Any]:
    ids = {"branch_id": str(branch.pk), "integration_id": str(integration.pk)}
    return {**ids, "store_mode": mode, "data": {} if mode in BY_HAND else DATA, **fields}


def errors_of(response: Any) -> dict[str, str]:
    return {error["field"]: error["code"] for error in response.json()["errors"]}


def assert_problem(response: Any, status: int, code: str, reason: str | None = None) -> None:
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert response["Content-Type"].startswith("application/problem+json")
    assert response.json().get("reason") == reason


# --- AC-INT-34: the answer ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_34_create_returns_the_link_everyone_reads(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    branch, integration, user = new_branch(org_a), new_integration(org_a, NAME), member(org_a, role)

    with capture_logs() as logs:
        response = post(client, user, org_a.id, body_for(branch, integration))

    assert response.status_code == 201
    body = response.json()
    link = BranchLink.objects.unscoped(PLATFORM).get()
    assert link.created_by_id == user.pk
    assert body["id"] == str(link.pk)
    assert (body["branch_id"], body["integration_id"]) == (str(branch.pk), str(integration.pk))
    assert (body["store_ref"], body["store_origin"]) == (link.store_ref, "created")
    assert (body["data"], body["is_active"], body["deactivated_at"]) == (DATA, True, None)
    assert body["allowed_actions"] == ["branch_link.deactivate"]
    detail = client.get(f"{URL}{link.pk}/", headers=as_member(user, org_a.id))
    assert detail.json() == body
    assert calls() == [ENSURE]
    [event] = recorded.events
    assert (str(event.action), event.organization_id) == ("branch_link.created", org_a.id)
    assert event.metadata == {"branch_link_id": str(link.pk), "store_origin": "created"}
    for value in (*secrets_of(NAME).values(), PLACE):
        assert value not in repr(logs) + repr(event)


def test_AC_INT_39_import_and_by_hand_modes_over_http(client: Client, org_a: Organization) -> None:
    integration, owner = new_integration(org_a, NAME), member(org_a, Role.OWNER)
    ref = provider_store().value
    imported = post(
        client, owner, org_a.id,
        body_for(new_branch(org_a, "Uno"), integration, "import", store_ref=ref),
    )  # fmt: skip
    assert imported.status_code == 201
    assert (imported.json()["store_ref"], imported.json()["store_origin"]) == (ref, "imported")
    assert calls() == [LIST]
    with provider_for("manual"):
        payload = body_for(new_branch(org_a, "Dos"), integration, "manual", store_ref="STORE-1")
        manual = post(client, owner, org_a.id, payload)
        payload = body_for(new_branch(org_a, "Tres"), integration, "none")
        del payload["data"]  # store_ref and data may be left out
        without = post(client, owner, org_a.id, payload)
    assert (manual.status_code, manual.json()["store_origin"]) == (201, "manual")
    assert (without.status_code, without.json()["store_ref"]) == (201, "")
    assert calls() == [LIST]


# --- AC-INT-34: another organization ---


@pytest.mark.parametrize("foreign", ["branch_id", "integration_id"])
def test_AC_INT_34_branch_or_integration_of_other_org_404(
    client: Client, org_a: Organization, foreign: str, recorded: RecordingSink
) -> None:
    org_b = new_org("B")
    payload = body_for(new_branch(org_a), new_integration(org_a, NAME))
    of_b = body_for(new_branch(org_b), new_integration(org_b, "Cuenta B"))
    owner = member(org_a, Role.OWNER)

    # An invalid mode too: whose object it is comes before what is wrong with the rest.
    for mode in ("create", "otro"):
        other = {**payload, "store_mode": mode, foreign: of_b[foreign]}
        missing = {**payload, "store_mode": mode, foreign: str(uuid.uuid4())}
        response = post(client, owner, org_a.id, other)
        assert_problem(response, 404, "not_found")
        assert constant_part(response) == constant_part(post(client, owner, org_a.id, missing))
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


# --- AC-INT-21, AC-INT-17 ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_21_operator_cannot_create_link(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    payload = body_for(new_branch(org_a), new_integration(org_a, NAME))
    assert_problem(post(client, member(org_a, role), org_a.id, payload), 403, "forbidden")
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


def test_AC_INT_17_suspended_rejects_create_link(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    payload = body_for(new_branch(org_a), new_integration(org_a, NAME))
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)
    assert_problem(post(client, owner, org_a.id, payload), 409, "organization_suspended")
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


# --- The body ---


def test_RN_INT_23_body_is_strict_and_never_calls(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    payload = body_for(new_branch(org_a), new_integration(org_a, NAME))
    owner = member(org_a, Role.OWNER)
    wrong: list[tuple[dict[str, Any], dict[str, str]]] = [
        ({"organization_id": str(org_a.id)}, {"organization_id": "unknown_field"}),
        ({"store_origin": "manual"}, {"store_origin": "unknown_field"}),
        ({"branch_id": "no-uuid"}, {"branch_id": "invalid"}),
        ({"branch_id": None, "integration_id": [1]},
         {"branch_id": "null", "integration_id": "invalid"}),
        ({"store_mode": "otro"}, {"store_mode": "invalid"}),
        ({"store_mode": None}, {"store_mode": "required"}),
        ({"store_mode": "manual"}, {"store_mode": "not_available"}),
        ({"store_ref": "STORE-1"}, {"store_ref": "unknown_field"}),
        ({"data": {}}, {"data.location": "required"}),
        ({"data": [PLACE]}, {"data": "invalid"}),
        ({"data": {**DATA, "floor": "2"}}, {"data.floor": "unknown_field"}),
        ({"data": {"location": "x" * 17_000}}, {"data": "too_large"}),
    ]  # fmt: skip
    for change, errors in wrong:
        response = post(client, owner, org_a.id, {**payload, **change})
        assert_problem(response, 400, "validation_error")
        assert errors_of(response) == errors
        assert PLACE not in response.content.decode()
    missing = post(client, owner, org_a.id, {})
    assert errors_of(missing) == {"branch_id": "required", "integration_id": "required"}
    assert_problem(post(client, owner, org_a.id, [payload]), 400, "validation_error")
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


@pytest.mark.parametrize("bad", ["\x00", "\ud800"], ids=["nul", "surrogate"])
def test_RN_INT_23_text_the_database_cannot_store_is_400_without_calls(
    client: Client, org_a: Organization, recorded: RecordingSink, bad: str
) -> None:
    """It used to create the Store and then fail the ``INSERT``, or fail before: both ``500``."""
    integration, owner = new_integration(org_a, NAME), member(org_a, Role.OWNER)
    payload = body_for(new_branch(org_a), integration)
    text = f"a{bad}b"
    cases: list[tuple[str, dict[str, Any], dict[str, str]]] = [
        ("create", {"data": {"location": text}}, {"data.location": "invalid"}),
        ("create", {"data": {**DATA, text: "x"}}, {"data": "unknown_field"}),
        ("create", {"branch_id": text}, {"branch_id": "invalid"}),
        ("create", {"store_mode": text}, {"store_mode": "invalid"}),
        ("import", {"store_ref": text}, {"store_ref": "invalid"}),
        ("manual", {"store_ref": text, "data": {}}, {"store_ref": "invalid"}),
    ]
    for mode, change, errors in cases:
        with provider_for(mode):
            response = post(
                client, owner, org_a.id, {**payload, "store_mode": mode, **change}
            )  # fmt: skip
        assert_problem(response, 400, "validation_error")
        assert errors_of(response) == errors
    unknown = post(client, owner, org_a.id, {**payload, text: "x"})
    assert_problem(unknown, 400, "validation_error")
    assert "unknown_field" in errors_of(unknown).values()
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


# --- The refusals of the service ---


@pytest.mark.parametrize(
    ("deactivate", "reason"),
    [(deactivate_integration, "integration_inactive"), (deactivate_branch, "branch_inactive")],
    ids=["integration", "branch"],
)
def test_AC_INT_46_inactive_integration_or_branch_is_409_without_calls(
    client: Client, org_a: Organization, deactivate: Change, reason: str
) -> None:
    owner, branch = member(org_a, Role.OWNER), new_branch(org_a)
    integration = new_integration(org_a, NAME)
    deactivate(integration, branch)
    response = post(client, owner, org_a.id, body_for(branch, integration))
    assert_problem(response, 409, "resource_inactive", reason)
    assert response.json()["title"] == "Recurso inactivo"
    assert (calls(), link_count()) == ([], 0)


def test_AC_INT_43_second_link_is_409_conflict_without_calls(
    client: Client, org_a: Organization
) -> None:
    branch, integration = new_branch(org_a), new_integration(org_a, NAME)
    insert(branch, integration)
    owner = member(org_a, Role.OWNER)
    response = post(client, owner, org_a.id, body_for(branch, integration))
    assert_problem(response, 409, "conflict")
    assert (calls(), link_count()) == ([], 1)


def test_AC_INT_39_create_without_the_capability_is_409(
    client: Client, org_a: Organization
) -> None:
    payload = body_for(new_branch(org_a), new_integration(org_a, NAME))
    with provider_for("manual"):
        response = post(client, member(org_a, Role.OWNER), org_a.id, payload)
    assert_problem(response, 409, "capability_not_supported")
    assert response.json()["title"] == "Operación no admitida por el proveedor"
    assert (calls(), link_count()) == ([], 0)


_AMBIGUOUS = ErrorReason.EXISTENCE_AMBIGUOUS


@pytest.mark.parametrize(
    ("raised", "reason"),
    [
        (ProviderUnavailable(provider_code="fake"), None),
        (ProviderRateLimited(provider_code="fake"), None),
        (ProviderUnknown(provider_code="fake", reason=_AMBIGUOUS), None),
        (ProviderAuthError(provider_code="fake"), "auth_invalid"),
        (ProviderValidationError(provider_code="fake"), "provider_validation"),
        (ProviderRejected(provider_code="fake"), "provider_rejected"),
    ],
    ids=lambda value: str(value),
)
def test_RN_INT_23_provider_refusal_is_503_or_409_and_saves_nothing(
    client: Client, org_a: Organization, raised: IntegrationError, reason: str | None
) -> None:
    payload = body_for(new_branch(org_a), new_integration(org_a, NAME))
    world.script(ENSURE, raised)

    response = post(client, member(org_a, Role.OWNER), org_a.id, payload)

    if reason is None:
        assert_problem(response, 503, "provider_unavailable")
        assert response.headers["Retry-After"] == "2"
        assert response.json()["title"] == "Proveedor no disponible"
        assert "detail" not in response.json()
    else:
        assert_problem(response, 409, "provider_rejected", reason)
        assert response.json()["title"] == "Rechazado por el proveedor"
        assert "Retry-After" not in response.headers
    text = response.content.decode()
    assert all(value not in text for value in (*secrets_of(NAME).values(), PLACE))
    assert _AMBIGUOUS.value not in text
    assert (calls(), link_count()) == ([ENSURE], 0)
