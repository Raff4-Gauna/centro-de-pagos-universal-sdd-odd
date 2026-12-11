"""``PATCH /api/integrations/{id}/``: the name and the configuration (RF-INT-04, design.md §6.1).

The body is ``{name?, configuration?}``, strict: ``environment`` is ``read_only`` (Q-414 a)) and any
other key (``credentials``, ``organization_id``…) is ``unknown_field``; nothing is written. The
configuration is the whole section, checked against the adapter's schema field by field and then
by its ``validate_fields`` with the stored environment (RN-INT-07); editing it never calls
``test_connection`` (AC-INT-31, RN-INT-22). ``integration.updated`` names the changed fields, never
their values. A name used by another active integration is ``409 conflict`` (Q-426). AC-INT-10:
another organization's is the ``404`` of one that does not exist; AC-INT-11: ``operator`` and
``viewer`` get ``403``; AC-INT-17: a suspended organization gets ``409 organization_suspended``.
Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client

from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import FieldSection
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.update_integration import update_integration
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api.test_webhook_key_regenerate import (
    member,
    no_cached_loggers,
    recorded,
)
from tests.integrations.services.test_create_integration import CrossFieldFake
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.api.probe import PLATFORM, as_member, constant_part, new_org
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

__all__ = ["no_cached_loggers", "recorded"]

NAME = "Cuenta 1"
LABEL = "Kiosco nuevo"
CONFIGURATION = {"statement_label": LABEL, "amount_hint": "12.50"}


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def patch(
    client: Client, user: User, organization_id: uuid.UUID, integration_id: Any, body: Any
) -> Any:
    return client.patch(
        f"/api/integrations/{integration_id}/",
        data=body,
        content_type="application/json",
        headers=as_member(user, organization_id),
    )


def stored(integration: Integration) -> Integration:
    return Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)


def errors_of(response: Any) -> dict[str, str]:
    return {error["field"]: error["code"] for error in response.json()["errors"]}


def assert_unchanged(integration: Integration) -> None:
    row = stored(integration)
    assert (row.name, row.configuration, row.environment) == (
        integration.name,
        integration.configuration,
        integration.environment,
    )
    assert row.updated_at == integration.updated_at


# --- AC-INT-31: editing the configuration is not a save of credentials ---


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_31_edit_configuration_never_calls_test_connection(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME, configuration={"statement_label": "Kiosco"})

    response = patch(
        client, member(org_a, role), org_a.id, integration.pk, {"configuration": CONFIGURATION}
    )

    assert response.status_code == 200
    assert world.operations == []
    row = stored(integration)
    assert row.configuration == CONFIGURATION
    assert (row.connection_status, row.connection_checked_at) == (
        integration.connection_status,
        integration.connection_checked_at,
    )
    body = response.json()
    assert body["id"] == str(integration.pk)
    assert body["management"]["configuration"] == CONFIGURATION
    [event] = recorded.events
    assert event.action == IntegrationsAuditAction.INTEGRATION_UPDATED
    assert event.metadata == {
        "integration_id": str(integration.pk),
        "changed_fields": ["configuration"],
    }
    assert LABEL not in repr(event)


def test_AC_INT_31_edit_configuration_field_issue_from_validate_fields_rejected_without_test_connection(  # noqa: E501
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    """The adapter's rule runs with the stored environment: a label is refused in production."""
    in_production = new_integration(org_a, NAME, environment="production")
    in_test = new_integration(org_a, "Cuenta 2")
    owner = member(org_a, Role.OWNER)
    CrossFieldFake.calls.clear()
    with registry_override(CrossFieldFake):
        refused = patch(
            client,
            owner,
            org_a.id,
            in_production.pk,
            {
                "name": "Cuenta 3",
                "configuration": {"statement_label": LABEL},
            },
        )
        assert CrossFieldFake.calls == [FieldSection.CONFIGURATION]
        # A section that fails field by field never reaches the adapter's rule.
        CrossFieldFake.calls.clear()
        typed = patch(
            client, owner, org_a.id, in_production.pk, {"configuration": {"max_items": "muchos"}}
        )
        assert CrossFieldFake.calls == []
        accepted = patch(
            client, owner, org_a.id, in_test.pk, {"configuration": {"statement_label": LABEL}}
        )

    assert refused.status_code == 400
    assert refused.json()["code"] == "validation_error"
    assert errors_of(refused) == {"configuration.statement_label": "invalid"}
    assert LABEL not in refused.content.decode()
    assert errors_of(typed) == {"configuration.max_items": "invalid"}
    assert_unchanged(in_production)
    assert accepted.status_code == 200
    assert stored(in_test).configuration == {"statement_label": LABEL}
    assert world.operations == []
    assert [event.metadata["integration_id"] for event in recorded.events] == [str(in_test.pk)]


def test_RN_INT_07_configuration_is_the_whole_section(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    """``configuration`` replaces the stored one; a key outside the schema is ``unknown_field``."""
    integration = new_integration(org_a, NAME, configuration={"statement_label": "Kiosco"})
    owner = member(org_a, Role.OWNER)

    unknown = patch(client, owner, org_a.id, integration.pk, {"configuration": {"otro": "x"}})
    not_object = patch(client, owner, org_a.id, integration.pk, {"configuration": None})
    replaced = patch(client, owner, org_a.id, integration.pk, {"configuration": {"max_items": 5}})

    assert errors_of(unknown) == {"configuration.otro": "unknown_field"}
    assert errors_of(not_object) == {"configuration": "invalid"}
    assert replaced.status_code == 200
    assert stored(integration).configuration == {"max_items": 5}
    assert [event.metadata["changed_fields"] for event in recorded.events] == [["configuration"]]


# --- RN-INT-01: the name ---


def test_RN_INT_01_rename_trims_and_audits_names_only(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)
    owner = member(org_a, Role.OWNER)

    renamed = patch(client, owner, org_a.id, integration.pk, {"name": "  Caja central  "})
    again = patch(client, owner, org_a.id, integration.pk, {"name": "Caja central"})
    empty = patch(client, owner, org_a.id, integration.pk, {})

    assert [response.status_code for response in (renamed, again, empty)] == [200, 200, 200]
    assert renamed.json()["name"] == "Caja central"
    assert stored(integration).name == "Caja central"
    [event] = recorded.events  # an edit that changes nothing writes nothing
    assert event.metadata == {"integration_id": str(integration.pk), "changed_fields": ["name"]}
    assert "Caja central" not in repr(event)


@pytest.mark.parametrize(
    ("name", "code"),
    [(None, "invalid"), (7, "invalid"), ("   ", "blank"), ("x" * 121, "max_length")],
)
def test_RN_INT_01_invalid_name_is_rejected(
    client: Client, org_a: Organization, name: Any, code: str
) -> None:
    integration = new_integration(org_a, NAME)

    response = patch(client, member(org_a, Role.OWNER), org_a.id, integration.pk, {"name": name})

    assert (response.status_code, errors_of(response)) == (400, {"name": code})
    assert_unchanged(integration)


def test_AC_INT_28_taken_name_is_conflict(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    new_integration(org_a, NAME)
    other = new_integration(org_a, "Cuenta 2")

    response = patch(
        client,
        member(org_a, Role.OWNER),
        org_a.id,
        other.pk,
        {
            "name": "cuenta 1",
            "configuration": CONFIGURATION,
        },
    )

    assert (response.status_code, response.json()["code"]) == (409, "conflict")
    assert_unchanged(other)
    assert recorded.events == []


# --- Q-414 a): the environment is read-only; the body is strict ---


def test_Q_414_environment_is_read_only(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)

    response = patch(
        client,
        member(org_a, Role.OWNER),
        org_a.id,
        integration.pk,
        {
            "name": "Cuenta nueva",
            "environment": "production",
        },
    )

    assert response.status_code == 400
    assert errors_of(response) == {"environment": "read_only"}
    assert_unchanged(integration)
    assert recorded.events == []


@pytest.mark.parametrize("key", ["credentials", "organization_id", "provider_code", "status"])
def test_AC_INT_02_other_keys_are_unknown_field(
    client: Client, org_a: Organization, key: str, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)

    response = patch(
        client,
        member(org_a, Role.OWNER),
        org_a.id,
        integration.pk,
        {
            "name": "Cuenta nueva",
            key: {"api_token": "fake-no-se-guarda"} if key == "credentials" else "x",
        },
    )

    assert response.status_code == 400
    assert errors_of(response) == {key: "unknown_field"}
    assert "fake-no-se-guarda" not in response.content.decode()
    assert_unchanged(integration)
    assert world.operations == []
    assert recorded.events == []


def test_RN_INT_07_body_that_is_not_an_object_is_rejected(
    client: Client, org_a: Organization
) -> None:
    integration = new_integration(org_a, NAME)

    response = patch(client, member(org_a, Role.OWNER), org_a.id, integration.pk, ["x"])

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert_unchanged(integration)


# --- AC-INT-10, AC-INT-11, AC-INT-17 ---


def test_AC_INT_10_patch_other_org_404(
    client: Client, org_a: Organization, recorded: RecordingSink
) -> None:
    of_b = new_integration(new_org("B"), NAME)
    owner = member(org_a, Role.OWNER)
    body = {"name": "Robada", "configuration": CONFIGURATION}

    foreign = patch(client, owner, org_a.id, of_b.pk, body)
    missing = patch(client, owner, org_a.id, uuid.uuid4(), body)

    assert (foreign.status_code, foreign.json()["code"]) == (404, "not_found")
    assert constant_part(foreign) == constant_part(missing)
    assert_unchanged(of_b)
    assert recorded.events == []


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
def test_AC_INT_11_operator_cannot_patch(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)

    response = patch(client, member(org_a, role), org_a.id, integration.pk, {"name": "Otra"})

    assert (response.status_code, response.json()["code"]) == (403, "forbidden")
    assert_unchanged(integration)
    assert recorded.events == []


@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_AC_INT_17_suspended_rejects_patch(
    client: Client, org_a: Organization, role: Role, recorded: RecordingSink
) -> None:
    integration = new_integration(org_a, NAME)
    user = member(org_a, role)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = patch(
        client,
        user,
        org_a.id,
        integration.pk,
        {
            "name": "Otra",
            "configuration": CONFIGURATION,
        },
    )

    assert (response.status_code, response.json()["code"]) == (409, "organization_suspended")
    assert_unchanged(integration)
    assert world.operations == []
    assert recorded.events == []


def test_RNF_INT_03_update_is_the_trigger_of_integration_updated() -> None:
    assert AUDIT_TRIGGERS[IntegrationsAuditAction.INTEGRATION_UPDATED] is update_integration
