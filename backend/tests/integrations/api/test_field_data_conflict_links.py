"""``409 field_data_outdated`` in links, registers and the provider's POS (AC-INT-49, Q-457 a)).

design.md §12.4 ("Respuesta por HTTP"), continued from ``test_field_data_conflict_integrations.py``
(its fixtures and helpers): the POS of a link's Store and creating a link or a register in a mode
that calls the provider answer the conflict and fail closed; ``create`` leaves no ``*_not_saved``
log, since the session never opened. Also: the codes that went first still do (§4.6, §6.1), the
operations that never build the context answer as before, the contract lists the code in the seven
operations and no stored value, field name, section, version nor ``kind`` reaches a response
(RNF-INT-01). Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
import yaml
from django.test import Client

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations.models import BranchLink, Integration
from apps.tenancy.models import Organization
from tests.contract.test_AC_PLT_23_openapi_up_to_date import CONTRACT
from tests.fakes.field_migrations import (
    CONFIGURATION_V1,
    CREDENTIALS_V1,
    RAISING_ADAPTER,
    STEP_MESSAGE,
)
from tests.integrations.api import test_field_data_conflict_integrations as base
from tests.integrations.api.test_field_data_conflict_integrations import (
    BY_HAND_ADAPTER,
    NAME,
    assert_conflict,
    check_refused,
    disconnected,
    outdated,
    owner_of,
    probe,
    reactivate,
    replace,
    send,
    stores,
)
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import insert as insert_link
from tests.integrations.test_branch_link_constraints import new_branch
from tests.integrations.test_cash_register_constraints import insert as insert_register
from tests.integrations.test_integration_constraints import INACTIVE
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

# The fixtures of the integrations' module.
outdated_registered = base.outdated_registered
opened = base.opened
org_a = base.org_a
no_cached_loggers = base.no_cached_loggers
recorded = base.recorded

LINKS, REGISTERS = "/api/branch-links/", "/api/cash-registers/"
STORE, POS, CAJA = "fake-store-62", "fake-pos-62", "Caja 62"
DATA = {"location": "fake-lugar-62"}
NOT_SAVED = {"integrations.branch_link_not_saved", "integrations.cash_register_not_saved"}


def link_with_store(
    organization: Organization, integration: Integration, **fields: Any
) -> BranchLink:
    values = {"store_ref": STORE, "store_origin": "created", **fields}
    return insert_link(new_branch(organization), integration, **values)


def pos(client: Client, user: User, organization: Organization, link: Any) -> Any:
    return send(client, "get", f"{LINKS}{link.pk}/provider-pos/", user, organization)


def link_body(branch: Any, integration: Any, mode: str, **fields: Any) -> dict[str, Any]:
    ids = {"branch_id": str(branch.pk), "integration_id": str(integration.pk)}
    reference = {"store_ref": STORE} if mode == "import" else {}
    data = DATA if mode in ("create", "import") else {}
    return {**ids, "store_mode": mode, "data": data, **reference, **fields}


def register_body(link: BranchLink, mode: str, **fields: Any) -> dict[str, Any]:
    ids = {"branch_id": str(link.branch_id), "integration_id": str(link.integration_id)}
    reference = {"provider_ref": POS} if mode in ("import", "manual") else {}
    return {**ids, "name": CAJA, "mode": mode, **reference, **fields}


def create_link(client: Client, user: User, organization: Organization, body: Any) -> Any:
    return send(client, "post", LINKS, user, organization, body)


def create_register(client: Client, user: User, organization: Organization, body: Any) -> Any:
    return send(client, "post", REGISTERS, user, organization, body)


# --- AC-INT-49: the three routes of links and registers ---


def test_AC_INT_49_provider_pos_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    link = link_with_store(org_a, outdated(new_integration(org_a, NAME)))
    user = owner_of(org_a)
    check_refused(org_a, lambda: pos(client, user, org_a, link), recorded, opened)


@pytest.mark.parametrize("mode", ["create", "import"])
def test_AC_INT_49_create_branch_link_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object], mode: str
) -> None:
    integration, branch = outdated(new_integration(org_a, NAME)), new_branch(org_a)
    body, user = link_body(branch, integration, mode), owner_of(org_a)
    logs = check_refused(org_a, lambda: create_link(client, user, org_a, body), recorded, opened)
    assert not NOT_SAVED & {entry["event"] for entry in logs}


@pytest.mark.parametrize("mode", ["create", "import"])
def test_AC_INT_49_create_cash_register_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object], mode: str
) -> None:
    link = link_with_store(org_a, outdated(new_integration(org_a, NAME)))
    body, user = register_body(link, mode), owner_of(org_a)
    run = lambda: create_register(client, user, org_a, body)  # noqa: E731
    logs = check_refused(org_a, run, recorded, opened)
    assert not NOT_SAVED & {entry["event"] for entry in logs}


# --- Q-457: the order does not change, only the code of that failure ---

Case = Callable[[Client, Organization, User], Any]


def _suspended(client: Client, org: Organization, user: User) -> Any:
    integration = outdated(new_integration(org, NAME))
    set_status(org, OrgStatus.SUSPENDED)
    return probe(client, user, org, integration)


def _transition(client: Client, org: Organization, user: User) -> Any:
    return replace(client, user, org, outdated(disconnected(org)))


def _without_credentials(client: Client, org: Organization, user: User) -> Any:
    return stores(client, user, org, outdated(disconnected(org)))


def _inactive(client: Client, org: Organization, user: User) -> Any:
    integration = outdated(new_integration(org, NAME, **INACTIVE))
    return create_link(client, user, org, link_body(new_branch(org), integration, "create"))


def _bad_body(client: Client, org: Organization, user: User) -> Any:
    body = {"credentials": {"api_token": "no-es-valido"}}
    return reactivate(client, user, org, outdated(disconnected(org)), body)


def _name_taken(client: Client, org: Organization, user: User) -> Any:
    link = link_with_store(org, outdated(new_integration(org, NAME)))
    insert_register(link, CAJA)
    return create_register(client, user, org, register_body(link, "create"))


def _without_store(client: Client, org: Organization, user: User) -> Any:
    """``400 mode: not_available`` goes before ``409 conflict`` (the code's order, §4.6)."""
    link = link_with_store(
        org, outdated(new_integration(org, NAME)), store_ref="", store_origin="none"
    )
    insert_register(link, CAJA)
    return create_register(client, user, org, register_body(link, "create"))


PRECEDENCE: dict[str, tuple[Case, int, str]] = {
    "suspended": (_suspended, 409, "organization_suspended"),
    "invalid_transition": (_transition, 409, "invalid_transition"),
    "integration_without_credentials": (
        _without_credentials,
        409,
        "integration_without_credentials",
    ),
    "resource_inactive": (_inactive, 409, "resource_inactive"),
    "body_400": (_bad_body, 400, "validation_error"),
    "register_conflict": (_name_taken, 409, "conflict"),
    "register_without_store": (_without_store, 400, "validation_error"),
}
# The field and code of the ``400`` cases: a ``400`` of another field would not be the same order.
FIELD_ERRORS: dict[str, dict[str, str]] = {"register_without_store": {"mode": "not_available"}}


@pytest.mark.parametrize("case", sorted(PRECEDENCE))
def test_Q_457_precedence_is_unchanged(client: Client, org_a: Organization, case: str) -> None:
    run, status, code = PRECEDENCE[case]
    response = run(client, org_a, owner_of(org_a))
    assert (response.status_code, response.json()["code"]) == (status, code)
    if case in FIELD_ERRORS:
        errors = {error["field"]: error["code"] for error in response.json()["errors"]}
        assert errors == FIELD_ERRORS[case]
    assert base.calls() == []


def test_Q_457_operations_without_provider_context_are_unchanged(
    client: Client, org_a: Organization, opened: list[object]
) -> None:
    """Reactivating an inactive one, by hand, a list without a Store and the detail: as before."""
    user = owner_of(org_a)
    inactive = outdated(new_integration(org_a, "Cuenta 3", **INACTIVE))
    by_hand = outdated(new_integration(org_a, NAME), BY_HAND_ADAPTER)
    with_pos = outdated(new_integration(org_a, "Cuenta 4"))
    without_store = insert_link(new_branch(org_a, "Sur"), with_pos)
    manual_link = insert_link(new_branch(org_a, "Norte"), by_hand)

    answers = [
        reactivate(client, user, org_a, inactive, {}),
        create_link(
            client,
            user,
            org_a,
            link_body(new_branch(org_a, "Oeste"), by_hand, "manual", store_ref=STORE),
        ),
        create_link(client, user, org_a, link_body(new_branch(org_a, "Este"), by_hand, "none")),
        create_register(client, user, org_a, register_body(manual_link, "manual")),
        pos(client, user, org_a, without_store),
        send(client, "get", f"{base.INTEGRATIONS}{by_hand.pk}/", user, org_a),
    ]

    assert [answer.status_code for answer in answers] == [200, 201, 201, 201, 200, 200]
    assert answers[4].json() == []
    assert (base.calls(), opened) == ([], [])


# --- the contract and what a response never says ---

SEVEN = [
    ("/api/integrations/{id}/test-connection/", "post"),
    ("/api/integrations/{id}/credentials/", "put"),
    ("/api/integrations/{id}/reactivate/", "post"),
    ("/api/integrations/{id}/provider-stores/", "get"),
    ("/api/branch-links/{id}/provider-pos/", "get"),
    ("/api/branch-links/", "post"),
    ("/api/cash-registers/", "post"),
]


def test_Q_457_openapi_documents_field_data_outdated() -> None:
    paths = yaml.safe_load(CONTRACT.read_bytes())["paths"]
    missing = [
        (path, method)
        for path, method in SEVEN
        if "field_data_outdated" not in paths[path][method]["responses"]["409"]["description"]
    ]
    assert missing == []


def test_RNF_INT_01_field_data_conflict_leaks_no_value(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    """A step that raises with the stored values in its message: the seven answers stay fixed."""
    user = owner_of(org_a)
    active = outdated(new_integration(org_a, NAME, public=dict(CREDENTIALS_V1)), RAISING_ADAPTER)
    gone = outdated(disconnected(org_a), RAISING_ADAPTER)
    link = link_with_store(org_a, active)

    answers = [
        probe(client, user, org_a, active),
        replace(client, user, org_a, active),
        reactivate(client, user, org_a, gone, {"credentials": dict(base.NEW_SET)}),
        stores(client, user, org_a, active),
        pos(client, user, org_a, link),
        create_link(client, user, org_a, link_body(new_branch(org_a, "Sur"), active, "create")),
        create_register(client, user, org_a, register_body(link, "import")),
    ]

    for answer in answers:
        assert_conflict(answer)
    said = "".join(answer.content.decode() for answer in answers)
    texts = [
        value
        for value in (*CONFIGURATION_V1.values(), *CREDENTIALS_V1.values())
        if isinstance(value, str)
    ]
    stored = [
        *CONFIGURATION_V1,
        *CREDENTIALS_V1,
        *texts,
        *secrets_of(NAME).values(),
        *base.NEW_SET.values(),
    ]
    internals = ["configuration", "credentials", "step_failed", "version", STEP_MESSAGE]
    assert [text for text in (*stored, *internals) if text in said] == []
    assert (recorded.events, opened, base.calls()) == ([], [], [])
