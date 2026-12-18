"""The routes of registers and POS use the credentials and never show them (T-INT-42; AC-INT-07).

``POST /api/cash-registers/`` and ``GET /api/branch-links/{id}/provider-pos/`` take no credential:
they decrypt the stored set for the provider, as the links do (``test_no_secret_in_links.py``, the
same checks). A value sent in the wrong field of a register is not echoed either; the name of an
unknown field is (Q-443 a)).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.engine import Operation, ProviderAuthError, ProviderRejected
from apps.integrations.models import CashRegister
from apps.integrations.providers.fake.world import world
from apps.integrations.services import create_cash_register
from tests.integrations.security.leaks import SpyAdapter
from tests.integrations.security.scene import Scene
from tests.integrations.security.test_no_secret_in_links import (
    ALERT,
    AUTH_FAILURE,
    RESOLVED,
    assert_seen,
    quoting,
)
from tests.tenancy.api.probe import PLATFORM

pytestmark = pytest.mark.django_db

_A = IntegrationsAuditAction
ENSURE, LIST = Operation.ENSURE_POS, Operation.LIST_POS
NOT_SAVED = "integrations.cash_register_not_saved"
Send = Callable[[Scene, dict[str, Any]], Any]


def registers() -> int:
    return CashRegister.objects.unscoped(PLATFORM).count()


def test_AC_INT_07_registers_and_pos_never_leak_the_secret(scene: Scene) -> None:
    link = scene.linked()
    created = scene.register(link)
    listed = scene.pos(link)
    [pos] = listed.json()
    # The POS belongs to the first register: importing it is refused before asking for the list.
    taken = scene.register(link, name="Caja 2", mode="import", provider_ref=pos["ref"])
    missing = scene.register(link, name="Caja 2", mode="import", provider_ref="fake-pos-otro")

    answers = (created, listed, taken, missing)
    assert [answer.status_code for answer in answers] == [201, 200, 409, 400]
    # The connection test, the Store, the POS, the list and the import that asked for it.
    assert SpyAdapter.received == [scene.old] * 5
    assert_seen(scene, RESOLVED, _A.CASH_REGISTER_CREATED)
    scene.assert_no_leak()


SENDS: list[tuple[Operation, Send]] = [(ENSURE, Scene.register), (LIST, Scene.pos)]


@pytest.mark.parametrize(("operation", "send"), SENDS, ids=["register", "pos"])
def test_AC_INT_07_refused_credentials_do_not_leak(
    scene: Scene, operation: Operation, send: Send
) -> None:
    link = scene.linked()
    world.script(operation, ProviderAuthError(provider_code="fake"))

    response = send(scene, link)

    assert (response.status_code, response.json()["reason"]) == (409, "auth_invalid")
    assert SpyAdapter.received == [scene.old] * 3
    assert_seen(scene, AUTH_FAILURE, _A.INTEGRATION_CONNECTION_STATUS_CHANGED)
    scene.assert_no_leak()


@pytest.mark.parametrize(("operation", "send"), SENDS, ids=["register", "pos"])
def test_AC_INT_07_rejection_whose_cause_quotes_the_secret(
    scene: Scene, operation: Operation, send: Send
) -> None:
    link = scene.linked()
    error = ProviderRejected(provider_code="fake", provider_error_code=scene.old["api_token"])
    error.__cause__ = quoting(scene)
    world.script(operation, error)

    response = send(scene, link)

    assert (response.status_code, response.json()["reason"]) == (409, "provider_rejected")
    assert SpyAdapter.received == [scene.old] * 3
    scene.assert_no_leak()


@pytest.mark.parametrize(
    ("operation", "send", "status", "event"),
    [
        # A write that fails is an ambiguous result with an alert; a read is the platform's 500.
        pytest.param(ENSURE, Scene.register, 503, ALERT, id="register"),
        pytest.param(LIST, Scene.pos, 500, "http.request", id="pos"),
    ],
)
def test_AC_INT_07_unexpected_error_that_quotes_the_secret(
    scene: Scene, operation: Operation, send: Send, status: int, event: str
) -> None:
    link = scene.linked()
    world.script(operation, quoting(scene))

    response = send(scene, link)

    assert response.status_code == status
    assert SpyAdapter.received == [scene.old] * 3
    assert_seen(scene, event)
    if status == 500:
        [failed] = [line for line in scene.watch.read_logs() if line.get("status") == 500]
        assert failed["exception_type"] == "RuntimeError"
    assert registers() == 0
    scene.assert_no_leak()


def test_AC_INT_07_register_not_saved_after_its_pos_does_not_leak(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: object) -> None:
        raise quoting(scene)

    link = scene.linked()
    monkeypatch.setattr(create_cash_register, "_insert", broken)

    assert scene.register(link).status_code == 500

    assert SpyAdapter.received == [scene.old] * 3
    assert_seen(scene, NOT_SAVED)
    scene.assert_no_leak()


MISPLACED: dict[str, Callable[[str], dict[str, Any]]] = {
    "branch_id": lambda secret: {"branch_id": secret},
    "integration_id": lambda secret: {"integration_id": secret},
    "mode": lambda secret: {"mode": secret},
    "name_nested": lambda secret: {"name": [secret]},
    "name_too_long": lambda secret: {"name": secret * 5},
    "name_nul": lambda secret: {"name": f"{secret}\x00"},
    "name_surrogate": lambda secret: {"name": f"{secret}\ud800"},
    "ref_not_wanted": lambda secret: {"provider_ref": secret},
    "ref_by_hand": lambda secret: {"mode": "manual", "provider_ref": secret},
    "ref_nested": lambda secret: {"mode": "import", "provider_ref": {"value": secret}},
    "ref_nul": lambda secret: {"mode": "import", "provider_ref": f"{secret}\x00"},
    "ref_surrogate": lambda secret: {"mode": "import", "provider_ref": f"{secret}\ud800"},
    "ref_not_listed": lambda secret: {"mode": "import", "provider_ref": secret},
    "top_level": lambda secret: {"api_token": secret},
    "top_level_name_surrogate": lambda secret: {f"{secret}\ud800": "x"},
}


@pytest.mark.parametrize("case", MISPLACED)
def test_AC_INT_07_rejected_register_does_not_echo_the_value(scene: Scene, case: str) -> None:
    link = scene.linked()

    response = scene.register(link, **MISPLACED[case](scene.new["api_token"]))

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    asked = case == "ref_not_listed"  # the only one that reaches the provider
    assert SpyAdapter.received == [scene.old] * (3 if asked else 2)
    assert registers() == 0
    scene.assert_no_leak()
