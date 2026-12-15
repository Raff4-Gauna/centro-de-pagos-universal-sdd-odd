"""The routes of links and Stores use the credentials and never show them (T-INT-41; AC-INT-07).

``POST /api/branch-links/`` and ``GET /api/integrations/{id}/provider-stores/`` take no credential:
they decrypt the stored set for the provider. Each path proves that the adapter received it and then
searches for it as ``test_no_secret_leaks.py`` does. A value sent in the wrong field of a link is
not echoed either; the name of an unknown field is, as in every route that takes no credentials
(Q-443 a)).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import Operation, ProviderAuthError, ProviderRejected
from apps.integrations.models import BranchLink
from apps.integrations.providers.fake.world import world
from apps.integrations.services import create_branch_link
from tests.integrations.security.leaks import SpyAdapter
from tests.integrations.security.scene import Scene
from tests.tenancy.api.probe import PLATFORM

pytestmark = pytest.mark.django_db

_A = IntegrationsAuditAction
ENSURE, LIST = Operation.ENSURE_STORE, Operation.LIST_STORES
RESOLVED = "integrations.context_resolved"
AUTH_FAILURE = "integrations.provider_auth_failure"
NOT_SAVED = "integrations.branch_link_not_saved"
ALERT = "integrations.provider_alert"


def quoting(scene: Scene) -> RuntimeError:
    return RuntimeError(f"the provider refused {scene.old} for {scene.old['api_token']}")


def links() -> int:
    return BranchLink.objects.unscoped(PLATFORM).count()


def assert_seen(scene: Scene, *expected: str) -> None:
    seen = scene.watch.messages() | set(scene.watch.actions())
    assert {str(event) for event in expected} <= seen


def test_AC_INT_07_links_and_stores_never_leak_the_secret(scene: Scene) -> None:
    scene.created()
    created = scene.link()
    listed = scene.stores()
    [store] = listed.json()
    # The Store belongs to the first link: importing it again is refused after asking for the list.
    taken = scene.link(store_mode="import", store_ref=store["ref"])
    missing = scene.link(store_mode="import", store_ref="fake-store-otro")

    answers = (created, listed, taken, missing)
    assert [answer.status_code for answer in answers] == [201, 200, 409, 400]
    # The connection test, the Store made, the list and the import that asked for it.
    assert SpyAdapter.received == [scene.old] * 4
    assert_seen(scene, RESOLVED, _A.BRANCH_LINK_CREATED)
    scene.assert_no_leak()


def send_link(scene: Scene) -> Any:
    return scene.link()


def send_stores(scene: Scene) -> Any:
    return scene.stores()


SENDS = [(ENSURE, send_link), (LIST, send_stores)]


@pytest.mark.parametrize(("operation", "send"), SENDS, ids=["link", "stores"])
def test_AC_INT_07_refused_credentials_do_not_leak(
    scene: Scene, operation: Operation, send: Callable[[Scene], Any]
) -> None:
    scene.created()
    world.script(operation, ProviderAuthError(provider_code="fake"))

    response = send(scene)

    assert (response.status_code, response.json()["reason"]) == (409, "auth_invalid")
    assert SpyAdapter.received == [scene.old] * 2
    assert_seen(scene, AUTH_FAILURE, _A.INTEGRATION_CONNECTION_STATUS_CHANGED)
    scene.assert_no_leak()


@pytest.mark.parametrize(("operation", "send"), SENDS, ids=["link", "stores"])
def test_AC_INT_07_rejection_whose_cause_quotes_the_secret(
    scene: Scene, operation: Operation, send: Callable[[Scene], Any]
) -> None:
    scene.created()
    error = ProviderRejected(provider_code="fake", provider_error_code=scene.old["api_token"])
    error.__cause__ = quoting(scene)
    world.script(operation, error)

    response = send(scene)

    assert (response.status_code, response.json()["reason"]) == (409, "provider_rejected")
    assert SpyAdapter.received == [scene.old] * 2
    scene.assert_no_leak()


@pytest.mark.parametrize(
    ("operation", "send", "status", "event"),
    [
        # A write that fails is an ambiguous result with an alert; a read is the platform's 500.
        pytest.param(ENSURE, send_link, 503, ALERT, id="link"),
        pytest.param(LIST, send_stores, 500, "http.request", id="stores"),
    ],
)
def test_AC_INT_07_unexpected_error_that_quotes_the_secret(
    scene: Scene, operation: Operation, send: Callable[[Scene], Any], status: int, event: str
) -> None:
    scene.created()
    world.script(operation, quoting(scene))

    response = send(scene)

    assert response.status_code == status
    assert SpyAdapter.received == [scene.old] * 2
    assert_seen(scene, event)
    if status == 500:
        [failed] = [line for line in scene.watch.read_logs() if line.get("status") == 500]
        assert failed["exception_type"] == "RuntimeError"
    assert links() == 0
    scene.assert_no_leak()


def test_AC_INT_07_link_not_saved_after_its_store_does_not_leak(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise quoting(scene)

    scene.created()
    monkeypatch.setattr(create_branch_link, "_insert", broken)

    assert scene.link().status_code == 500

    assert SpyAdapter.received == [scene.old] * 2
    assert_seen(scene, NOT_SAVED)
    scene.assert_no_leak()


MISPLACED: dict[str, Callable[[str], dict[str, Any]]] = {
    "branch_id": lambda secret: {"branch_id": secret},
    "integration_id": lambda secret: {"integration_id": secret},
    "store_mode": lambda secret: {"store_mode": secret},
    "store_ref_not_wanted": lambda secret: {"store_ref": secret},
    "store_ref_nul": lambda secret: {"store_mode": "import", "store_ref": f"{secret}\x00"},
    "store_ref_surrogate": lambda secret: {"store_mode": "import", "store_ref": f"{secret}\ud800"},
    "store_ref_not_listed": lambda secret: {"store_mode": "import", "store_ref": secret},
    "data_is_text": lambda secret: {"data": secret},
    "data_nested": lambda secret: {"data": {"location": [secret]}},
    "data_nul": lambda secret: {"data": {"location": f"{secret}\x00"}},
    "data_surrogate": lambda secret: {"data": {"location": f"{secret}\ud800"}},
    "data_unknown_field": lambda secret: {"data": {"location": "Centro", "otro": secret}},
    "data_name_surrogate": lambda secret: {"data": {"location": "Centro", f"{secret}\ud800": "x"}},
    "top_level": lambda secret: {"api_token": secret},
    "top_level_name_surrogate": lambda secret: {f"{secret}\ud800": "x"},
}


@pytest.mark.parametrize("case", MISPLACED)
def test_AC_INT_07_rejected_link_does_not_echo_the_value(scene: Scene, case: str) -> None:
    scene.created()

    response = scene.link(**MISPLACED[case](scene.new["api_token"]))

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    asked = case == "store_ref_not_listed"  # the only one that reaches the provider
    assert SpyAdapter.received == [scene.old] * (2 if asked else 1)
    assert links() == 0
    scene.assert_no_leak()
