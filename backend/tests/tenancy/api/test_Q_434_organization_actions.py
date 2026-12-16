"""The active organization's ``allowed_actions`` bring the actions of other modules that no
resource can bring (RF-TEN-03, RN-TEN-09): the one that shows SPEC-04's section (Q-434 a)) and the
ones that create its resources (Q-447 a)).

Each module names its own in ``settings.TENANCY_ORGANIZATION_ACTIONS``: ``apps.tenancy`` imports
none of them (``tests/architecture/test_tenancy_boundary.py``). The lists are literal on purpose:
SPEC-02's part must not change, in content nor in order.
"""

from __future__ import annotations

import pytest
import yaml
from django.test import Client

from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.integrations.domain.permissions import INTEGRATIONS_ACTIONS, IntegrationsAction
from apps.tenancy.api.serializers.organizations import ORGANIZATION_ACTIONS
from apps.tenancy.domain.permissions import TENANCY_ACTIONS, TenancyAction
from tests.contract.test_AC_PLT_23_openapi_up_to_date import CONTRACT
from tests.tenancy.api.probe import add_member, as_member, new_org, new_user

CURRENT = "/api/organizations/current/"
SECTION = "integration_provider.list"
CREATES = ["integration.create", "branch_link.create", "cash_register.create"]
SPEC_02_MANAGER = [
    "org.read",
    "org.update",
    "member.list",
    "member.change_role",
    "member.revoke",
    "member.leave",
    "invitation.list",
    "invitation.create",
    "invitation.resend",
    "invitation.revoke",
    "branch.read",
    "branch.create",
    "branch.update",
    "branch.deactivate",
    "branch.reactivate",
]
SPEC_02_MANAGER_SUSPENDED = [
    "org.read",
    "member.list",
    "member.revoke",
    "member.leave",
    "invitation.list",
    "invitation.revoke",
    "branch.read",
]
SPEC_02_READER = ["org.read", "member.leave", "branch.read"]


def actions_of(client: Client, role: Role, status: OrgStatus) -> list[str]:
    organization = new_org("Acme", status)
    user = new_user(role.value)
    add_member(organization, user, role)
    response = client.get(CURRENT, headers=as_member(user, organization.id))
    assert response.status_code == 200
    actions: list[str] = response.json()["allowed_actions"]
    return actions


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_Q_447_owner_and_admin_get_the_creates_after_the_section(
    client: Client, role: Role
) -> None:
    assert actions_of(client, role, OrgStatus.ACTIVE) == [*SPEC_02_MANAGER, SECTION, *CREATES]


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_Q_447_suspended_keeps_the_section_and_drops_the_creates(
    client: Client, role: Role
) -> None:
    """Listing the providers is a READ; creating is a WRITE (RN-TEN-18, AC-TEN-28)."""
    assert actions_of(client, role, OrgStatus.SUSPENDED) == [*SPEC_02_MANAGER_SUSPENDED, SECTION]


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.OPERATOR, Role.VIEWER])
@pytest.mark.parametrize("status", list(OrgStatus))
def test_Q_434_operator_and_viewer_get_none_of_them(
    client: Client, role: Role, status: OrgStatus
) -> None:
    assert actions_of(client, role, status) == SPEC_02_READER


def test_Q_447_only_the_authorized_actions_are_added_with_their_own_spec() -> None:
    """The specs are SPEC-04's objects, not a copy of its roles; nothing else comes in."""
    assert ORGANIZATION_ACTIONS[: len(TENANCY_ACTIONS)] == tuple(TENANCY_ACTIONS.values())
    added = ORGANIZATION_ACTIONS[len(TENANCY_ACTIONS) :]
    assert [spec.name for spec in added] == [SECTION, *CREATES]
    for spec in added:
        assert spec is INTEGRATIONS_ACTIONS[IntegrationsAction(spec.name)]
        assert spec.name not in set(TenancyAction)


def test_Q_434_contract_names_the_wider_enum_only_on_the_organization() -> None:
    """Members and invitations keep ``TenancyActionEnum``: they never bring another module's."""
    schemas = yaml.safe_load(CONTRACT.read_bytes())["components"]["schemas"]

    def enum_of(component: str) -> str:
        [ref] = schemas[component]["properties"]["allowed_actions"]["items"].values()
        return str(ref).rsplit("/", 1)[1]

    assert enum_of("CurrentOrganization") == "OrganizationActionEnum"
    assert schemas["OrganizationActionEnum"]["enum"] == [*SPEC_02_MANAGER, SECTION, *CREATES]
    assert schemas["TenancyActionEnum"]["enum"] == SPEC_02_MANAGER
    for component in ("OrganizationMember", "OrganizationInvitation", "CreatedInvitation"):
        assert enum_of(component) == "TenancyActionEnum"
