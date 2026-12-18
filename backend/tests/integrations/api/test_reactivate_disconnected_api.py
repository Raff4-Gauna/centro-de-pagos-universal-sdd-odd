"""``POST …/reactivate/`` with ``{credentials}`` and the strict lifecycle bodies (T-INT-34).

What the API adds to ``services/integration_lifecycle.py`` (its outcomes and races are tested
there): ``200`` with the integration as its manager reads it plus ``connection_test`` (only when a
set was tested); each refusal as its ``application/problem+json`` (design.md §6.1, §6.2); a set for
one that is not disconnected is ``409 invalid_transition``, never a ``200`` that ignores it (§4.3);
any other key of the body, and any key at all on ``deactivate/`` and ``disconnect/``, is
``unknown_field`` and nothing runs. AC-INT-10, AC-INT-11 and AC-INT-17 also with a body. No
credential comes back (RN-INT-04). Values are synthetic.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.test import Client

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import ErrorReason, ProviderAuthError
from apps.integrations.errors import IntegrationChangedMeanwhile
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import account_of
from apps.integrations.providers.fake.world import world
from apps.tenancy.models import Organization
from tests.integrations.api.test_lifecycle_api import (
    actions,
    assert_unchanged,
    fake_registered,
    has_set,
    org_a,
)
from tests.integrations.api.test_replace_credentials_api import (
    ACCESS_NEW,
    CONNECTION,
    NEW_SET,
    assert_no_secret,
    assert_problem,
    connection_tests,
    errors_of,
)
from tests.integrations.api.test_webhook_key_regenerate import (
    member,
    no_cached_loggers,
    recorded,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import (
    DISCONNECTED,
    INACTIVE,
    new_integration,
)
from tests.integrations.services.test_manual_connection_test import connected, unreachable
from tests.tenancy.api.probe import as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers", "org_a", "recorded"]

_A = IntegrationsAuditAction
BODY = {"credentials": NEW_SET}
ACCOUNT = account_of(ACCESS_NEW)


def post(
    client: Client,
    user: User,
    organization: Organization,
    integration_id: Any,
    payload: Any,
    action: str = "reactivate",
) -> Any:
    return client.post(
        f"/api/integrations/{integration_id}/{action}/",
        data=payload,
        content_type="application/json",
        headers=as_member(user, organization.id),
    )


def disconnected(organization: Organization, **fields: Any) -> Integration:
    return new_integration(organization, **{"account": ACCOUNT, **DISCONNECTED, **fields})


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_33_reactivate_with_new_set_answers_integration_and_connection_test(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = disconnected(org_a)

    response = post(client, member(org_a, role), org_a, integration.pk, BODY)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["status"]) == (str(integration.pk), "active")
    assert body["connection_test"] == {"result": "connected", "reason": None}
    assert "credentials" not in body
    management = body["management"]
    assert (management["account_id"], management["disconnected_at"]) == (ACCOUNT, None)
    assert management["credentials"]["secret_fields"] == [
        {"name": "api_token", "configured": True},
        {"name": "webhook_secret", "configured": True},
    ]
    assert has_set(integration)
    assert connection_tests() == 1
    assert actions(recorded) == [
        _A.INTEGRATION_REACTIVATED,
        _A.INTEGRATION_CONNECTION_STATUS_CHANGED,
    ]
    assert_no_secret(response)


def test_AC_INT_45_unreachable_reactivation_answers_200_with_its_reason(
    client: Client, org_a: Organization
) -> None:
    integration = disconnected(org_a)
    world.script(CONNECTION, unreachable(ErrorReason.TIMEOUT))

    response = post(client, member(org_a, Role.ADMIN), org_a, integration.pk, BODY)

    assert response.status_code == 200
    body = response.json()
    assert body["connection_test"] == {"result": "connection_error", "reason": "timeout"}
    assert body["management"]["account_unconfirmed"] is True


@pytest.mark.parametrize(
    ("outcome", "status", "code", "reason"),
    [
        pytest.param(
            ProviderAuthError(provider_code="fake"),
            400,
            "connection_test_failed",
            "auth_invalid",
            id="auth_invalid",
        ),
        pytest.param(connected("fake-acct-otra"), 409, "account_mismatch", None, id="mismatch"),
    ],
)
def test_AC_INT_42_refusals_of_the_test_stay_disconnected(
    client: Client,
    org_a: Organization,
    outcome: Any,
    status: int,
    code: str,
    reason: str | None,
    recorded: RecordingSink,
) -> None:
    integration = disconnected(org_a)
    world.script(CONNECTION, outcome)

    response = post(client, member(org_a, Role.OWNER), org_a, integration.pk, BODY)

    assert_problem(response, status, code)
    assert response.json().get("reason") == reason
    assert_no_secret(response)
    assert_unchanged(integration, with_set=False)
    assert recorded.events == []


def test_AC_INT_42_account_held_elsewhere_is_constant_409(
    client: Client, org_a: Organization
) -> None:
    integration = disconnected(org_a)
    org_b = new_org("B")
    holder = new_integration(org_b, "Cuenta de B", account=ACCOUNT)

    response = post(client, member(org_a, Role.OWNER), org_a, integration.pk, BODY)

    assert_problem(response, 409, "account_already_connected")
    text = response.content.decode()
    for value in (str(holder.pk), holder.name, str(org_b.id), ACCOUNT):
        assert value not in text
    assert_unchanged(integration, with_set=False)


def test_RN_INT_06_changed_meanwhile_is_409_conflict(
    client: Client, org_a: Organization, monkeypatch: pytest.MonkeyPatch
) -> None:
    def changed(*args: object, **kwargs: object) -> Any:
        raise IntegrationChangedMeanwhile()

    target = "apps.integrations.services.integration_lifecycle.reactivate_with_credentials"
    monkeypatch.setattr(target, changed)
    response = post(client, member(org_a, Role.OWNER), org_a, uuid.uuid4(), BODY)
    assert_problem(response, 409, "conflict")


# --- The body: {credentials?} on reactivate, nothing on deactivate and disconnect ---


@pytest.mark.parametrize("state", [{}, INACTIVE], ids=["active", "inactive"])
@pytest.mark.parametrize("credentials", [NEW_SET, {}, None], ids=["set", "empty", "null"])
def test_RN_INT_18_credentials_on_one_not_disconnected_are_409_never_a_silent_200(
    client: Client,
    org_a: Organization,
    state: dict[str, Any],
    credentials: Any,
    recorded: RecordingSink,
) -> None:
    integration = new_integration(org_a, **state)

    response = post(
        client, member(org_a, Role.OWNER), org_a, integration.pk, {"credentials": credentials}
    )

    assert_problem(response, 409, "invalid_transition")
    assert_unchanged(integration)
    assert connection_tests() == 0
    [event] = recorded.events
    assert event.action == _A.TRANSITION_REJECTED
    assert event.metadata["event"] == "reactivate_with_credentials"


@pytest.mark.parametrize(
    ("payload", "errors"),
    [
        pytest.param({}, {"credentials": "required"}, id="no_credentials"),
        pytest.param({"credentials": None}, {"credentials": "required"}, id="null"),
        pytest.param({"credentials": {}}, {"credentials.api_token": "required"}, id="empty"),
        pytest.param(
            {"credentials": {"api_token": "mal-formado"}},
            {"credentials.api_token": "invalid"},
            id="invalid_field",
        ),
        pytest.param(
            {**BODY, "organization_id": "otra", "name": "Otro"},
            {"non_field_errors": "unknown_field"},
            id="unknown_keys",
        ),
    ],
)
def test_AC_INT_33_invalid_body_rejected_before_provider(
    client: Client,
    org_a: Organization,
    payload: Any,
    errors: dict[str, str],
    recorded: RecordingSink,
) -> None:
    integration = disconnected(org_a)

    response = post(client, member(org_a, Role.OWNER), org_a, integration.pk, payload)

    assert_problem(response, 400, "validation_error")
    assert errors_of(response) == errors
    assert "mal-formado" not in response.content.decode()
    assert_no_secret(response)
    assert connection_tests() == 0
    assert_unchanged(integration, with_set=False)
    assert recorded.events == []


@pytest.mark.parametrize("action", ["deactivate", "reactivate", "disconnect"])
def test_RN_INT_18_lifecycle_bodies_are_strict(
    client: Client, org_a: Organization, action: str, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, **(INACTIVE if action == "reactivate" else {}))
    user = member(org_a, Role.OWNER)

    unknown = post(client, user, org_a, integration.pk, {"reason": "porque-si"}, action)
    listed = post(client, user, org_a, integration.pk, ["no-es-objeto"], action)

    assert_problem(unknown, 400, "validation_error")
    # Only the route that takes credentials hides the name (Q-443 a)).
    named = "non_field_errors" if action == "reactivate" else "reason"
    assert errors_of(unknown) == {named: "unknown_field"}
    assert_problem(listed, 400, "validation_error")
    assert "porque-si" not in unknown.content.decode()
    assert_unchanged(integration)
    assert recorded.events == []
    assert post(client, user, org_a, integration.pk, {}, action).status_code == 200


@pytest.mark.parametrize("action", ["deactivate", "disconnect"])
def test_RN_INT_18_credentials_are_unknown_on_deactivate_and_disconnect(
    client: Client, org_a: Organization, action: str
) -> None:
    integration = new_integration(org_a)

    response = post(client, member(org_a, Role.ADMIN), org_a, integration.pk, BODY, action)

    assert_problem(response, 400, "validation_error")
    assert errors_of(response) == {"credentials": "unknown_field"}
    assert_no_secret(response)
    assert_unchanged(integration)


# --- AC-INT-10, AC-INT-11, AC-INT-17 with a new set: the provider is never called ---


def test_AC_INT_10_reactivate_with_credentials_other_org_404(
    client: Client, org_a: Organization
) -> None:
    theirs = disconnected(new_org("B"))
    owner = member(org_a, Role.OWNER)

    foreign = post(client, owner, org_a, theirs.pk, BODY)
    missing = post(client, owner, org_a, uuid.uuid4(), BODY)

    assert_problem(foreign, 404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert connection_tests() == 0
    assert_unchanged(theirs, with_set=False)


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_cannot_reactivate_with_credentials(
    client: Client, org_a: Organization, role: Role
) -> None:
    integration = disconnected(org_a)

    response = post(client, member(org_a, role), org_a, integration.pk, BODY)

    assert_problem(response, 403, "forbidden")
    assert connection_tests() == 0
    assert_unchanged(integration, with_set=False)


def test_AC_INT_17_suspended_rejects_reactivate_with_credentials(
    client: Client, org_a: Organization
) -> None:
    integration = disconnected(org_a)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = post(client, owner, org_a, integration.pk, BODY)

    assert_problem(response, 409, "organization_suspended")
    assert connection_tests() == 0
    assert_unchanged(integration, with_set=False)
