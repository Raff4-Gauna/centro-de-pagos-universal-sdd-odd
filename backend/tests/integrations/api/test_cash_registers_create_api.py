"""``POST /api/cash-registers/`` (RF-INT-09, RN-INT-12, design.md §4.6, §6.1; T-INT-40).

The route of ``services/create_cash_register.py``, whose rules are tested there. Here, what the API
adds: ``201`` with the representation every role reads, ``is_usable`` included; the strict body;
each refusal as its ``application/problem+json`` (design.md §6.2), the ``503`` with ``Retry-After``;
AC-INT-19, a ``Branch`` or an integration of another organization is the ``404`` of one that does
not exist; AC-INT-21, ``operator`` and ``viewer`` get ``403``; AC-INT-17, a suspended organization
gets ``409``. Nothing is saved nor audited in a refusal, and the provider is called only when the
test says so. Values are synthetic.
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
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.models import BranchLink, CashRegister
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.integrations.api.test_webhook_key_regenerate import member, no_cached_loggers, recorded
from tests.integrations.services.test_create_branch_link import (
    NAME,
    calls,
    fake_registered,
    provider_for,
)
from tests.integrations.services.test_create_cash_register import (
    CAJA,
    link_to_store,
    provider_pos,
)
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import INACTIVE, new_branch
from tests.integrations.test_branch_link_constraints import insert as insert_link
from tests.integrations.test_cash_register_constraints import register_count
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "recorded"]

URL = "/api/cash-registers/"
ENSURE, LIST = Operation.ENSURE_POS, Operation.LIST_POS


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def post(client: Client, user: User, organization_id: uuid.UUID, payload: Any) -> Any:
    headers = as_member(user, organization_id)
    return client.post(URL, data=payload, content_type="application/json", headers=headers)


def body_for(link: BranchLink, mode: str = "create", **fields: Any) -> dict[str, Any]:
    ids = {"branch_id": str(link.branch_id), "integration_id": str(link.integration_id)}
    return {**ids, "name": CAJA, "mode": mode, **fields}


def errors_of(response: Any) -> dict[str, str]:
    return {error["field"]: error["code"] for error in response.json()["errors"]}


def assert_problem(response: Any, status: int, code: str, reason: str | None = None) -> None:
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert response["Content-Type"].startswith("application/problem+json")
    assert response.json().get("reason") == reason


# --- AC-INT-35, AC-INT-21: the answer ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_35_create_returns_the_register_everyone_reads(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    link, user = link_to_store(org_a), member(org_a, role)

    with capture_logs() as logs:
        response = post(client, user, org_a.id, body_for(link, name="  Caja Norte "))

    assert response.status_code == 201
    body = response.json()
    register = CashRegister.objects.unscoped(PLATFORM).get()
    assert register.created_by_id == user.pk
    assert (body["id"], body["name"]) == (str(register.pk), "Caja Norte")
    assert (body["branch_id"], body["integration_id"]) == (
        str(link.branch_id),
        str(link.integration_id),
    )
    assert (body["provider_ref"], body["origin"]) == (register.provider_ref, "created")
    assert (body["is_active"], body["is_usable"]) == (True, True)
    assert body["allowed_actions"] == ["cash_register.update", "cash_register.deactivate"]
    detail = client.get(f"{URL}{register.pk}/", headers=as_member(user, org_a.id))
    assert detail.json() == body
    assert calls() == [ENSURE]
    [event] = recorded.events
    assert (str(event.action), event.organization_id) == ("cash_register.created", org_a.id)
    assert event.metadata == {"cash_register_id": str(register.pk), "origin": "created"}
    for value in secrets_of(NAME).values():
        assert value not in repr(logs) + repr(event) + response.content.decode()


def test_AC_INT_35_import_and_manual_over_http(client: Client, org_a: Organization) -> None:
    link, owner = link_to_store(org_a), member(org_a, Role.OWNER)
    ref = provider_pos(link)
    imported = post(client, owner, org_a.id, body_for(link, "import", provider_ref=ref))
    assert (imported.status_code, imported.json()["origin"]) == (201, "imported")
    assert imported.json()["provider_ref"] == ref
    assert calls() == [LIST]
    with provider_for("manual"):
        payload = body_for(link, "manual", name="Caja 2", provider_ref="POS-1")
        manual = post(client, owner, org_a.id, payload)
    assert (manual.status_code, manual.json()["origin"]) == (201, "manual")
    assert calls() == [LIST]


# --- AC-INT-19: another organization, no active link ---


@pytest.mark.parametrize("foreign", ["branch_id", "integration_id"])
def test_AC_INT_19_branch_or_integration_of_other_org_404(
    client: Client, org_a: Organization, foreign: str, recorded: RecordingSink
) -> None:
    payload = body_for(link_to_store(org_a))
    of_b = body_for(link_to_store(new_org("B")))
    owner = member(org_a, Role.OWNER)

    # An invalid mode too: whose object it is comes before what is wrong with the rest.
    for mode in ("create", "otro"):
        other = {**payload, "mode": mode, foreign: of_b[foreign]}
        missing = {**payload, "mode": mode, foreign: str(uuid.uuid4())}
        response = post(client, owner, org_a.id, other)
        assert_problem(response, 404, "not_found")
        assert constant_part(response) == constant_part(post(client, owner, org_a.id, missing))
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


@pytest.mark.parametrize("reason", ["missing", "inactive"])
def test_AC_INT_19_without_an_active_link_is_409(
    client: Client, org_a: Organization, reason: str
) -> None:
    branch, integration = new_branch(org_a), new_integration(org_a, NAME)
    if reason == "inactive":
        insert_link(branch, integration, **INACTIVE)
    ids = {"branch_id": str(branch.pk), "integration_id": str(integration.pk)}
    payload = {**ids, "name": CAJA, "mode": "create"}
    response = post(client, member(org_a, Role.OWNER), org_a.id, payload)
    assert_problem(response, 409, "branch_link_required", reason)
    assert response.json()["title"] == "Falta el vínculo con la integración"
    assert (calls(), register_count()) == ([], 0)


# --- AC-INT-21, AC-INT-17 ---


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_21_operator_cannot_create_cash_register(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    payload = body_for(link_to_store(org_a))
    assert_problem(post(client, member(org_a, role), org_a.id, payload), 403, "forbidden")
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


def test_AC_INT_17_suspended_rejects_create_cash_register(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    payload, owner = body_for(link_to_store(org_a)), member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)
    assert_problem(post(client, owner, org_a.id, payload), 409, "organization_suspended")
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


# --- The body ---


def test_RN_INT_12_body_is_strict_and_never_calls(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    payload, owner = body_for(link_to_store(org_a)), member(org_a, Role.OWNER)
    wrong: list[tuple[dict[str, Any], dict[str, str]]] = [
        ({"organization_id": str(org_a.id)}, {"organization_id": "unknown_field"}),
        ({"origin": "manual"}, {"origin": "unknown_field"}),
        ({"a\ud800": "x"}, {"non_field_errors": "unknown_field"}),
        ({"branch_id": "no-uuid"}, {"branch_id": "invalid"}),
        ({"mode": "otro"}, {"mode": "invalid"}),
        ({"mode": "manual", "provider_ref": "POS-1"}, {"mode": "not_available"}),
        ({"mode": "import"}, {"provider_ref": "required"}),
        ({"mode": "import", "provider_ref": "a\x00"}, {"provider_ref": "invalid"}),
        ({"mode": "import", "provider_ref": "a\ud800"}, {"provider_ref": "invalid"}),
        ({"provider_ref": "POS-1"}, {"provider_ref": "unknown_field"}),
        ({"name": None}, {"name": "required"}),
        ({"name": "  "}, {"name": "blank"}),
        ({"name": "x" * 121}, {"name": "max_length"}),
        ({"name": "Caja\x00"}, {"name": "invalid"}),
        ({"name": "Caja\ud800"}, {"name": "invalid"}),
        ({"name": "\u200b"}, {"name": "invalid"}),  # Q-441 a): nothing left to send
    ]
    for change, errors in wrong:
        response = post(client, owner, org_a.id, {**payload, **change})
        assert_problem(response, 400, "validation_error")
        assert errors_of(response) == errors
    missing = post(client, owner, org_a.id, {})
    assert errors_of(missing) == {"branch_id": "required", "integration_id": "required"}
    assert_problem(post(client, owner, org_a.id, [payload]), 400, "validation_error")
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


def test_RN_INT_12_link_without_a_store_is_400_without_calls(
    client: Client, org_a: Organization
) -> None:
    """Q-442 a)."""
    link = insert_link(new_branch(org_a), new_integration(org_a, NAME))
    response = post(client, member(org_a, Role.OWNER), org_a.id, body_for(link))
    assert_problem(response, 400, "validation_error")
    assert errors_of(response) == {"mode": "not_available"}
    assert (calls(), register_count()) == ([], 0)


# --- The refusals of the service ---


def test_AC_INT_46_inactive_integration_is_409_without_calls(
    client: Client, org_a: Organization
) -> None:
    baja = new_integration(
        org_a, "Baja", status="inactive", deactivated_at=INACTIVE["deactivated_at"]
    )
    link = insert_link(new_branch(org_a), baja)
    response = post(client, member(org_a, Role.OWNER), org_a.id, body_for(link))
    assert_problem(response, 409, "resource_inactive", "integration_inactive")
    assert (calls(), register_count()) == ([], 0)


def test_AC_INT_35_create_without_the_capability_is_409(
    client: Client, org_a: Organization
) -> None:
    payload = body_for(link_to_store(org_a))
    with provider_for("manual"):
        response = post(client, member(org_a, Role.OWNER), org_a.id, payload)
    assert_problem(response, 409, "capability_not_supported")
    assert (calls(), register_count()) == ([], 0)


def test_Q_413_taken_name_is_409_conflict_without_calls(
    client: Client, org_a: Organization
) -> None:
    link, owner = link_to_store(org_a), member(org_a, Role.OWNER)
    assert post(client, owner, org_a.id, body_for(link)).status_code == 201
    world.operations.clear()
    response = post(client, owner, org_a.id, body_for(link, name=CAJA.upper()))
    assert_problem(response, 409, "conflict")
    assert (calls(), register_count()) == ([], 1)


_AMBIGUOUS, _MISMATCH = ErrorReason.EXISTENCE_AMBIGUOUS, ErrorReason.POS_STORE_MISMATCH


@pytest.mark.parametrize(
    ("raised", "reason"),
    [
        (ProviderUnavailable(provider_code="fake"), None),
        (ProviderRateLimited(provider_code="fake"), None),
        (ProviderUnknown(provider_code="fake", reason=_AMBIGUOUS), None),
        (ProviderAuthError(provider_code="fake"), "auth_invalid"),
        (ProviderValidationError(provider_code="fake", reason=_MISMATCH), "pos_store_mismatch"),
    ],
    ids=lambda value: str(value),
)
def test_RN_INT_12_provider_refusal_is_503_or_409_and_saves_nothing(
    client: Client, org_a: Organization, raised: IntegrationError, reason: str | None
) -> None:
    payload = body_for(link_to_store(org_a))
    world.script(ENSURE, raised)

    response = post(client, member(org_a, Role.OWNER), org_a.id, payload)

    if reason is None:
        assert_problem(response, 503, "provider_unavailable")
        assert response.headers["Retry-After"] == "2"
        assert "detail" not in response.json()
    else:
        assert_problem(response, 409, "provider_rejected", reason)
        assert "Retry-After" not in response.headers
    text = response.content.decode()
    assert all(value not in text for value in secrets_of(NAME).values())
    assert _AMBIGUOUS.value not in text
    assert (calls(), register_count()) == ([ENSURE], 0)
