"""``409 provider_not_registered`` in links, registers and the provider's POS (AC-INT-51, Q-422 a)).

design.md §6.2, continued from ``test_provider_not_registered_integrations.py`` (its fixtures and
helpers): the POS of a link's Store, creating a link in any mode and a register in a known mode
answer the conflict and fail closed; ``create`` leaves no ``*_not_saved`` log, since nothing was
tried. Also: the codes that went first still do and the lists look the adapter up first (§6.1), the
contract lists the code in the eight operations, the resolution of the context logs the case at
ERROR (§3.10) and no provider, name nor stored value reaches a response (RNF-INT-01). Values are
synthetic.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import yaml
from django.test import Client
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus
from apps.common.tenancy.current import tenant_scope
from apps.identity.models import User
from apps.integrations.engine import ProviderNotRegistered
from apps.integrations.services.resolve_context import resolve_integration_context
from apps.tenancy.models import Organization
from tests.contract.test_AC_PLT_23_openapi_up_to_date import CONTRACT
from tests.integrations.api import test_provider_not_registered_integrations as base
from tests.integrations.api.test_field_data_conflict_integrations import (
    OTHER,
    calls,
    disconnected,
    owner_of,
    probe,
    reactivate,
    replace,
    stores,
)
from tests.integrations.api.test_field_data_conflict_links import (
    NOT_SAVED,
    STORE,
    create_link,
    create_register,
    link_body,
    link_with_store,
    pos,
    register_body,
)
from tests.integrations.api.test_provider_not_registered_integrations import (
    CONTEXT_RESOLVED,
    LOG,
    NAME,
    NEW_SET,
    RENAMED,
    RETIRED,
    Check,
    assert_conflict,
    edit,
    retired,
)
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import insert as insert_link
from tests.integrations.test_branch_link_constraints import new_branch
from tests.tenancy.api.probe import new_org
from tests.tenancy.locking import set_status, system_ctx

pytestmark = pytest.mark.django_db

# The fixtures of the integrations' module.
fake_registered = base.fake_registered
refused = base.refused
opened = base.opened
org_a = base.org_a
no_cached_loggers = base.no_cached_loggers
recorded = base.recorded

PUBLIC = {"client_id": "fake-publico-64"}
CONFIGURATION = {"label": "fake-config-64"}


# --- AC-INT-51: the three routes of links and registers ---


def test_AC_INT_51_provider_pos_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check
) -> None:
    integration = retired(new_integration(org_a, NAME))
    link, user = link_with_store(org_a, integration), owner_of(org_a)
    refused(lambda: pos(client, user, org_a, link), integration, "list_pos")


@pytest.mark.parametrize("mode", ["create", "import", "manual", "none"])
def test_AC_INT_51_create_branch_link_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check, mode: str
) -> None:
    """Every mode: which ones the provider admits is the adapter's to say (design.md §6.1)."""
    integration, branch = retired(new_integration(org_a, NAME)), new_branch(org_a)
    by_hand = {"store_ref": STORE} if mode == "manual" else {}
    body, user = link_body(branch, integration, mode, **by_hand), owner_of(org_a)
    run = lambda: create_link(client, user, org_a, body)  # noqa: E731
    logs = refused(run, integration, "create_branch_link")
    assert not NOT_SAVED & {entry["event"] for entry in logs}


@pytest.mark.parametrize("mode", ["create", "import", "manual"])
def test_AC_INT_51_create_cash_register_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check, mode: str
) -> None:
    integration = retired(new_integration(org_a, NAME))
    link, user = link_with_store(org_a, integration), owner_of(org_a)
    body = register_body(link, mode)
    run = lambda: create_register(client, user, org_a, body)  # noqa: E731
    logs = refused(run, integration, "create_cash_register")
    assert not NOT_SAVED & {entry["event"] for entry in logs}


def test_Q_422_lists_look_the_adapter_up_first(
    client: Client, org_a: Organization, refused: Check
) -> None:
    """Before ``integration_without_credentials`` and the empty list of a link without a Store."""
    user = owner_of(org_a)
    gone = retired(disconnected(org_a))
    refused(lambda: stores(client, user, org_a, gone), gone, "list_stores")
    active = retired(new_integration(org_a, NAME))
    without_store = insert_link(new_branch(org_a, "Sur"), active)
    refused(lambda: pos(client, user, org_a, without_store), active, "list_pos")


# --- Q-422 a): the codes that went first still do, without looking the adapter up ---

Case = Callable[[Client, Organization, User], Any]


def _suspended(client: Client, org: Organization, user: User) -> Any:
    integration = retired(new_integration(org, NAME))
    set_status(org, OrgStatus.SUSPENDED)
    return probe(client, user, org, integration)


def _integration_not_found(client: Client, org: Organization, user: User) -> Any:
    """One of another organization: the same ``404`` as one that does not exist."""
    return stores(client, user, org, retired(new_integration(new_org("B"), NAME)))


def _branch_not_found(client: Client, org: Organization, user: User) -> Any:
    integration = retired(new_integration(org, NAME))
    body = link_body(new_branch(new_org("B")), integration, "none")
    return create_link(client, user, org, body)


def _link_not_found(client: Client, org: Organization, user: User) -> Any:
    other = new_org("B")
    return pos(client, user, org, link_with_store(other, retired(new_integration(other, NAME))))


def _transition(client: Client, org: Organization, user: User) -> Any:
    return replace(client, user, org, retired(disconnected(org)), {"credentials": dict(NEW_SET)})


def _credentials_required(client: Client, org: Organization, user: User) -> Any:
    return reactivate(client, user, org, retired(disconnected(org)), {})


def _blank_name(client: Client, org: Organization, user: User) -> Any:
    integration = retired(new_integration(org, NAME))
    return edit(client, user, org, integration, {"name": "", "configuration": {}})


def _unknown_mode(client: Client, org: Organization, user: User) -> Any:
    link = link_with_store(org, retired(new_integration(org, NAME)))
    return create_register(client, user, org, register_body(link, "otro"))


# One case for each of the eight operations, with what it checks before the adapter.
PRECEDENCE: dict[str, tuple[Case, int, str]] = {
    "suspended": (_suspended, 409, "organization_suspended"),
    "integration_not_found": (_integration_not_found, 404, "not_found"),
    "branch_not_found": (_branch_not_found, 404, "not_found"),
    "link_not_found": (_link_not_found, 404, "not_found"),
    "invalid_transition": (_transition, 409, "invalid_transition"),
    "credentials_required": (_credentials_required, 400, "validation_error"),
    "blank_name": (_blank_name, 400, "validation_error"),
    "unknown_mode": (_unknown_mode, 400, "validation_error"),
}
# The field and code of the ``400`` cases: a ``400`` of another field would not be the same order.
FIELD_ERRORS: dict[str, dict[str, str]] = {
    "credentials_required": {"credentials": "required"},
    "blank_name": {"name": "blank"},
    "unknown_mode": {"mode": "invalid"},
}


@pytest.mark.parametrize("case", sorted(PRECEDENCE))
def test_Q_422_precedence_is_unchanged(client: Client, org_a: Organization, case: str) -> None:
    run, status, code = PRECEDENCE[case]
    with capture_logs() as logs:
        response = run(client, org_a, owner_of(org_a))
    assert (response.status_code, response.json()["code"]) == (status, code)
    if case in FIELD_ERRORS:
        errors = {error["field"]: error["code"] for error in response.json()["errors"]}
        assert errors == FIELD_ERRORS[case]
    assert LOG not in {entry["event"] for entry in logs}
    assert calls() == []


# --- the contract, the resolution's log and what a response never says ---

EIGHT = [
    ("/api/integrations/{id}/test-connection/", "post"),
    ("/api/integrations/{id}/credentials/", "put"),
    ("/api/integrations/{id}/reactivate/", "post"),
    ("/api/integrations/{id}/", "patch"),
    ("/api/integrations/{id}/provider-stores/", "get"),
    ("/api/branch-links/{id}/provider-pos/", "get"),
    ("/api/branch-links/", "post"),
    ("/api/cash-registers/", "post"),
]


def test_Q_422_openapi_documents_provider_not_registered() -> None:
    paths = yaml.safe_load(CONTRACT.read_bytes())["paths"]
    missing = [
        (path, method)
        for path, method in EIGHT
        if "provider_not_registered" not in paths[path][method]["responses"]["409"]["description"]
    ]
    assert missing == []


def test_Q_422_context_resolved_logs_error(org_a: Organization, opened: list[object]) -> None:
    """The resolution still raises the engine's error (SPEC-06, SPEC-07), now logged at ERROR."""
    integration, ctx = retired(new_integration(org_a, NAME)), system_ctx(org_a.id)

    with capture_logs() as logs, tenant_scope(ctx), pytest.raises(ProviderNotRegistered):
        resolve_integration_context(ctx, integration.pk, operation="test_connection")

    entries = [entry for entry in logs if entry["event"] == CONTEXT_RESOLVED]
    assert [(entry["log_level"], entry["result"]) for entry in entries] == [
        ("error", "provider_not_registered")
    ]
    assert opened == []


def test_RNF_INT_01_provider_not_registered_leaks_no_value(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    """The eight answers: the same fixed body, without the provider, a name nor a stored value."""
    user = owner_of(org_a)
    active = retired(
        new_integration(org_a, NAME, public=dict(PUBLIC), configuration=dict(CONFIGURATION))
    )
    gone = retired(disconnected(org_a))
    link = link_with_store(org_a, active)
    new_set = {"credentials": dict(NEW_SET)}

    answers = [
        probe(client, user, org_a, active),
        replace(client, user, org_a, active, new_set),
        reactivate(client, user, org_a, gone, new_set),
        edit(client, user, org_a, active, {"name": RENAMED, "configuration": dict(CONFIGURATION)}),
        stores(client, user, org_a, active),
        pos(client, user, org_a, link),
        create_link(client, user, org_a, link_body(new_branch(org_a, "Sur"), active, "create")),
        create_register(client, user, org_a, register_body(link, "import")),
    ]

    for answer in answers:
        assert_conflict(answer)
    said = "".join(answer.content.decode() for answer in answers)
    stored = [
        RETIRED,
        NAME,
        OTHER,
        RENAMED,
        *secrets_of(NAME).values(),
        *NEW_SET.values(),
        *PUBLIC.values(),
        *CONFIGURATION.values(),
    ]
    internals = ["ProviderNotRegistered", "registry", "Traceback"]
    assert [text for text in (*stored, *internals) if text in said] == []
    assert (recorded.events, opened, calls()) == ([], [], [])
