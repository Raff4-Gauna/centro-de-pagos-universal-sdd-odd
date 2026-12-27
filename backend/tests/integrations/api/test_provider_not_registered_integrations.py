"""``409 provider_not_registered`` where the API needs the adapter (AC-INT-51, Q-422 a)).

design.md §6.2: an integration whose provider is out of the engine's registry stays visible, and
each operation of the API that needs its adapter answers ``409 provider_not_registered`` with a
fixed ``detail`` that never names the provider, never ``500``. It fails closed: nothing written, no
audit event, nothing decrypted, and one ERROR log ``integrations.provider_not_registered`` with the
operation (design.md §3.10). Here the five routes of an integration (the connection test, replacing
its credentials, reactivating a disconnected one with a new set, editing its configuration, the
Stores of the provider), what still works without the adapter, and that the conflict chains
nothing; links, registers, the precedence, the contract, the log of the resolution and the leak
check are ``test_provider_not_registered_links.py``. Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, MutableMapping
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client
from structlog.testing import capture_logs

from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.current import tenant_scope
from apps.identity.models import User
from apps.integrations.errors import ProviderNotRegisteredConflict
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import registered_adapter
from apps.integrations.services import integration_lifecycle, provider_lookup, replace_credentials
from apps.integrations.services import test_connection as connection_test
from apps.integrations.services.create_branch_link import create_branch_link
from apps.integrations.services.create_cash_register import create_cash_register
from apps.integrations.services.update_integration import update_integration
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.api import test_field_data_conflict_integrations as base
from tests.integrations.api.test_field_data_conflict_integrations import (
    calls,
    disconnected,
    owner_of,
    probe,
    reactivate,
    replace,
    send,
    state,
    stores,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.integrations.services.test_resolve_context import new_integration
from tests.integrations.test_branch_link_constraints import insert as insert_link
from tests.integrations.test_branch_link_constraints import new_branch
from tests.tenancy.api.probe import PLATFORM

pytestmark = pytest.mark.django_db

# The fixtures of the T-INT-62 module that register no adapter.
opened = base.opened
org_a = base.org_a
no_cached_loggers = base.no_cached_loggers
recorded = base.recorded

INTEGRATIONS = base.INTEGRATIONS
RETIRED = "fake_retired"  # never registered: a provider that left the registry
LOG = "integrations.provider_not_registered"
CONTEXT_RESOLVED = "integrations.context_resolved"
CODE, TITLE = "provider_not_registered", "Proveedor no registrado"
DETAIL = (
    "El proveedor de esta integración ya no está disponible en el Hub: no se puede operar con ella."
)
NAME, RENAMED = "Cuenta 1", "Cuenta 64"
NEW_SET = {"api_token": "fake-juego-nuevo-64"}
STORE, POS = "fake-store-64", "fake-pos-64"

Logs = list[MutableMapping[str, Any]]
Check = Callable[[Callable[[], Any], Integration, str], Logs]


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    """Only the fake is in the registry; an empty world and the whole quota."""
    world.reset()
    cache.clear()
    with registry_override(FakeAdapter):
        yield
    world.reset()
    cache.clear()


def retired(integration: Integration) -> Integration:
    """Its provider left the registry; the row and its credential set stay as they were."""
    rows = Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk)
    rows.update(provider_code=RETIRED)
    return rows.get()


def edit(
    client: Client, user: User, organization: Organization, integration: Any, body: Any
) -> Any:
    return send(client, "patch", f"{INTEGRATIONS}{integration.pk}/", user, organization, body)


def assert_conflict(response: Any) -> None:
    """``409 provider_not_registered``, its fixed text and nothing else."""
    assert response.status_code == 409
    assert response["Content-Type"].startswith("application/problem+json")
    body = response.json()
    assert (body["code"], body["title"], body["detail"]) == (CODE, TITLE, DETAIL)
    assert not {"reason", "errors"} & body.keys()


@pytest.fixture
def refused(org_a: Organization, recorded: RecordingSink, opened: list[object]) -> Check:
    """AC-INT-51 by HTTP: the conflict; no row, event, decryption nor call; one ERROR log."""

    def check(run: Callable[[], Any], integration: Integration, operation: str) -> Logs:
        before = state(org_a)
        recorded.clear()
        world.operations.clear()

        with capture_logs() as logs:
            response = run()

        assert_conflict(response)
        assert (state(org_a), recorded.events, opened, calls()) == (before, [], [], [])
        entries = [entry for entry in logs if entry["event"] == LOG]
        seen = [
            (entry["log_level"], entry["integration_id"], entry["operation"]) for entry in entries
        ]
        assert seen == [("error", str(integration.pk), operation)]
        assert entries[0]["provider_code"] == RETIRED
        assert CONTEXT_RESOLVED not in {entry["event"] for entry in logs}
        return logs

    return check


# --- AC-INT-51: the five routes of an integration ---


def test_AC_INT_51_test_connection_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check
) -> None:
    integration, user = retired(new_integration(org_a, NAME)), owner_of(org_a)
    refused(lambda: probe(client, user, org_a, integration), integration, "manual")


def test_AC_INT_51_replace_credentials_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check
) -> None:
    integration, user = retired(new_integration(org_a, NAME)), owner_of(org_a)
    body = {"credentials": dict(NEW_SET)}
    refused(lambda: replace(client, user, org_a, integration, body), integration, "replace")


def test_AC_INT_51_reactivate_with_credentials_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check
) -> None:
    integration, user = retired(disconnected(org_a)), owner_of(org_a)
    body = {"credentials": dict(NEW_SET)}
    refused(lambda: reactivate(client, user, org_a, integration, body), integration, "reactivate")


def test_AC_INT_51_edit_configuration_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check
) -> None:
    """With a new name too: the transaction takes the rename back with the rest."""
    integration, user = retired(new_integration(org_a, NAME)), owner_of(org_a)
    body = {"name": RENAMED, "configuration": {}}
    refused(lambda: edit(client, user, org_a, integration, body), integration, "edit")


def test_AC_INT_51_provider_stores_answers_provider_not_registered(
    client: Client, org_a: Organization, refused: Check
) -> None:
    integration, user = retired(new_integration(org_a, NAME)), owner_of(org_a)
    refused(lambda: stores(client, user, org_a, integration), integration, "list_stores")


# --- AC-INT-51: what does not need the adapter answers as before ---


def test_AC_INT_51_operations_without_adapter_still_work(
    client: Client, org_a: Organization, opened: list[object]
) -> None:
    """The detail, a rename, deactivating, reactivating an inactive one, the key, disconnecting."""
    integration, user = retired(new_integration(org_a, NAME)), owner_of(org_a)
    path = f"{INTEGRATIONS}{integration.pk}/"

    with capture_logs() as logs:
        answers = [
            send(client, "get", path, user, org_a),
            edit(client, user, org_a, integration, {"name": RENAMED}),
            send(client, "post", f"{path}deactivate/", user, org_a, {}),
            reactivate(client, user, org_a, integration, {}),
            send(client, "post", f"{path}webhook-key/regenerate/", user, org_a),
            send(client, "post", f"{path}disconnect/", user, org_a, {}),
        ]

    assert [answer.status_code for answer in answers] == [200] * len(answers)
    assert answers[0].json()["provider_available"] is False
    assert answers[1].json()["name"] == RENAMED
    assert answers[-1].json()["status"] == "disconnected"
    assert LOG not in {entry["event"] for entry in logs}
    assert (calls(), opened) == ([], [])


# --- design.md §6.2: raised outside the except block (C-06) ---


def _services(organization: Organization) -> list[Callable[[], Any]]:
    """The eight operations by their services, and the selector itself."""
    ctx = admin_of(organization)
    active = retired(new_integration(organization, NAME))
    gone = retired(disconnected(organization))
    link = insert_link(new_branch(organization), active, store_ref=STORE, store_origin="created")
    branch = new_branch(organization, "Sur")

    def run(call: Callable[[], Any]) -> Callable[[], Any]:
        def scoped() -> Any:
            with tenant_scope(ctx):
                return call()

        return scoped

    return [
        run(lambda: connection_test.run_manual_connection_test(ctx, active.pk)),
        run(lambda: replace_credentials.replace_credentials(ctx, active.pk, credentials=NEW_SET)),
        run(
            lambda: integration_lifecycle.reactivate_with_credentials(
                ctx, gone.pk, credentials=NEW_SET
            )
        ),
        run(lambda: update_integration(ctx, active.pk, {"configuration": {}})),
        run(lambda: provider_lookup.list_provider_stores(ctx, active.pk)),
        run(lambda: provider_lookup.list_provider_pos(ctx, link.pk)),
        run(
            lambda: create_branch_link(
                ctx, branch_id=branch.pk, integration_id=active.pk, store_mode="none"
            )
        ),
        run(
            lambda: create_cash_register(
                ctx,
                branch_id=link.branch_id,
                integration_id=active.pk,
                name="Caja 64",
                mode="manual",
                provider_ref=POS,
            )
        ),
        lambda: registered_adapter(active, operation="any"),
    ]


def _while_handling(run: Callable[[], Any]) -> ProviderNotRegisteredConflict:
    """The conflict ``run`` raises while another exception is being handled."""
    try:
        raise KeyError(uuid.uuid4().hex)
    except KeyError:
        try:
            run()
        except ProviderNotRegisteredConflict as conflict:
            return conflict
    pytest.fail("no conflict")


def test_Q_422_conflict_is_not_chained(org_a: Organization) -> None:
    """Neither ``__cause__`` nor ``__context__`` keeps the engine's error, also mid-handling."""
    for run in _services(org_a):
        with pytest.raises(ProviderNotRegisteredConflict) as caught:
            run()
        assert (caught.value.__cause__, caught.value.__context__) == (None, None)
        handling = _while_handling(run)
        assert (handling.__cause__, handling.__context__) == (None, None)
