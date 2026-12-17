"""No credential in logs, answers, errors, audit events nor tables (T-INT-41; RNF-INT-01, C-06).

AC-INT-07 runs each path that touches a credential with a synthetic secret, through the real
routes or services, and then searches for it, whole, in part or encoded (``leaks.py``). A path
proves first that the secret really went through it: the adapter received it and the logs and
events of the path are among what is searched. The error paths are here too: an adapter that
quotes the secret in what it raises, and an unexpected ``500`` in the platform's access log
(T-PLT-13). AC-INT-08 reads the tables by plain SQL.
"""

from __future__ import annotations

import base64
import json
import uuid
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import pytest
from django.core.cache import cache
from django.db import connection
from rest_framework.exceptions import NotFound

from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.audit_events import IntegrationsAuditAction
from apps.integrations.domain.credential_cipher import CredentialDecryptError
from apps.integrations.engine import (
    CreateChargeRequest,
    Operation,
    ProviderAuthError,
    ProviderRejected,
    ProviderUnknown,
)
from apps.integrations.models import CredentialSet
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.locks import lock_integration_for_new_charge
from apps.integrations.services.provider_gateway import provider_session
from tests.integrations.engine.stubs import make_request
from tests.integrations.security.leaks import (
    SpyAdapter,
    assert_clean,
    core_of,
    database_text,
    leaks,
    needles,
    new_core,
    new_set,
)
from tests.integrations.security.scene import CONNECTION, Scene
from tests.integrations.services.test_resolve_context import task_ctx
from tests.tenancy.api.probe import PLATFORM, new_org

pytestmark = pytest.mark.django_db

_A = IntegrationsAuditAction
TESTED = "integrations.connection_test"
CHANGED = "integrations.connection_status_changed"
RESOLVED = "integrations.context_resolved"
AUTH_FAILURE = "integrations.provider_auth_failure"


def create(scene: Scene) -> list[Any]:
    scene.created()
    scene.read()
    assert SpyAdapter.received == [scene.old]
    return [TESTED, _A.INTEGRATION_CREATED]


def create_rejected(scene: Scene) -> list[Any]:
    world.script(CONNECTION, ProviderAuthError(provider_code="fake"))
    assert scene.create(credentials=scene.old).json()["reason"] == "auth_invalid"
    assert SpyAdapter.received == [scene.old]
    return [TESTED]


def replace(scene: Scene) -> list[Any]:
    scene.created()
    scene.same_account()
    response = scene.on("credentials/", {"credentials": scene.new}, "put")
    assert response.status_code == 200
    scene.read()
    assert SpyAdapter.received == [scene.old, scene.new]
    return [TESTED, _A.INTEGRATION_CREDENTIALS_REPLACED]


def replace_with_another_account(scene: Scene) -> list[Any]:
    scene.created()
    response = scene.on("credentials/", {"credentials": scene.new}, "put")
    assert response.json()["code"] == "account_mismatch"
    assert SpyAdapter.received == [scene.old, scene.new]
    return [TESTED]


def connection_test_auth_invalid(scene: Scene) -> list[Any]:
    scene.created()
    world.script(CONNECTION, ProviderAuthError(provider_code="fake"))
    response = scene.on("test-connection/")
    assert response.json()["connection_reason"] == "auth_invalid"
    assert SpyAdapter.received == [scene.old, scene.old]  # the second one, decrypted
    return [TESTED, RESOLVED, CHANGED, _A.INTEGRATION_CONNECTION_STATUS_CHANGED]


def resolve(scene: Scene) -> list[Any]:
    scene.created()
    credentials = scene.resolve().credentials
    assert {name: credentials.get(name) for name in credentials.names()} == scene.old
    return [RESOLVED]


def resolve_from_another_organization(scene: Scene) -> list[Any]:
    scene.created()
    scene.organization = new_org("B")
    with pytest.raises(NotFound) as raised:
        scene.resolve()
    scene.watch.answers.append(repr(raised.value))
    return [RESOLVED]


def resolve_undecryptable(scene: Scene) -> list[Any]:
    scene.created()
    [row] = CredentialSet.objects.unscoped(PLATFORM).all()
    broken = bytes(row.ciphertext)[:-1] + bytes([bytes(row.ciphertext)[-1] ^ 1])
    CredentialSet.objects.unscoped(PLATFORM).update(ciphertext=broken)
    with pytest.raises(CredentialDecryptError):
        scene.resolve()
    assert scene.on("test-connection/").status_code == 500
    return [RESOLVED, "http.request"]


def session_auth_error(scene: Scene) -> list[Any]:
    """A real operation: the provider refuses the set (RF-INT-13)."""
    scene.created()
    ctx = task_ctx(scene.organization)
    integration_id = uuid.UUID(scene.integration_id)
    with (  # noqa: PT012 - the error is raised inside the session, as an operation does
        tenant_scope(ctx),
        pytest.raises(ProviderAuthError),
        provider_session(ctx, integration_id, operation=Operation.GET_CHARGE) as adapter,
    ):
        assert adapter.context.credentials.get("api_token") == scene.old["api_token"]
        raise ProviderAuthError(provider_code="fake") from RuntimeError(repr(scene.old))
    return [RESOLVED, AUTH_FAILURE, CHANGED, _A.INTEGRATION_CONNECTION_STATUS_CHANGED]


def disconnect(scene: Scene) -> list[Any]:
    scene.disconnected()
    scene.read()
    assert not CredentialSet.objects.unscoped(PLATFORM).exists()
    return [_A.INTEGRATION_DISCONNECTED]


def reactivate(scene: Scene) -> list[Any]:
    scene.disconnected()
    scene.same_account()
    assert scene.on("reactivate/", {"credentials": scene.new}).status_code == 200
    scene.read()
    assert SpyAdapter.received == [scene.old, scene.new]
    return [TESTED, CHANGED, _A.INTEGRATION_REACTIVATED]


def reactivate_rejected(scene: Scene) -> list[Any]:
    scene.disconnected()
    world.script(CONNECTION, ProviderAuthError(provider_code="fake"))
    response = scene.on("reactivate/", {"credentials": scene.new})
    assert response.json()["code"] == "connection_test_failed"
    assert SpyAdapter.received == [scene.old, scene.new]
    return [TESTED]


PATHS: list[Callable[[Scene], list[Any]]] = [
    create,
    create_rejected,
    replace,
    replace_with_another_account,
    connection_test_auth_invalid,
    resolve,
    resolve_from_another_organization,
    resolve_undecryptable,
    session_auth_error,
    disconnect,
    reactivate,
    reactivate_rejected,
]


@pytest.mark.parametrize("path", PATHS, ids=lambda path: path.__name__)
def test_AC_INT_07_secret_never_leaks(scene: Scene, path: Callable[[Scene], list[Any]]) -> None:
    expected = path(scene)

    # What the path should say is among what is searched: an empty capture would pass for nothing.
    seen = scene.watch.messages() | set(scene.watch.actions())
    assert {str(event) for event in expected} <= seen
    scene.assert_no_leak()


# --- The adapter quotes the secret in what it raises ---


def quoting(secrets: dict[str, str]) -> RuntimeError:
    return RuntimeError(f"the provider refused {secrets} for {secrets['api_token']}")


def chained(secrets: dict[str, str]) -> Exception:
    """A taxonomy error whose cause quotes the secrets, as an SDK's does."""
    error = ProviderRejected(provider_code="fake", provider_error_code=secrets["api_token"])
    error.__cause__ = quoting(secrets)
    return error


def _test(scene: Scene) -> Any:
    return scene.on("test-connection/")


def _replace(scene: Scene) -> Any:
    return scene.on("credentials/", {"credentials": scene.new}, "put")


def _reactivate(scene: Scene) -> Any:
    assert scene.on("disconnect/", {}).status_code == 200
    return scene.on("reactivate/", {"credentials": scene.new})


def _create(scene: Scene) -> Any:
    return scene.create(credentials=scene.new, name="Cuenta 2")


@pytest.mark.parametrize("make_error", [quoting, chained])
@pytest.mark.parametrize("send", [_create, _replace, _test, _reactivate])
def test_AC_INT_07_adapter_error_that_quotes_the_secret(
    scene: Scene, send: Callable[[Scene], Any], make_error: Callable[[dict[str, str]], Exception]
) -> None:
    scene.created()
    used = scene.old if send is _test else scene.new
    world.script(CONNECTION, make_error(used))

    response = send(scene)

    assert SpyAdapter.received[-1] == used
    if make_error is quoting:
        assert response.status_code == 500
        # The access log keeps the type and the frames of what nobody expected (T-PLT-13).
        [failed] = [line for line in scene.watch.read_logs() if line.get("status") == 500]
        assert failed["exception_type"] == "RuntimeError"
        assert failed["exception_frames"]
    elif send is not _test:
        assert response.json()["reason"] == "provider_rejected"
    scene.assert_no_leak()


def test_AC_INT_07_operation_that_fails_with_the_secret_is_wrapped_without_it(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: SpyAdapter, request: CreateChargeRequest) -> Any:
        self.remember()
        raise quoting(SpyAdapter.received[-1])

    scene.created()
    monkeypatch.setattr(SpyAdapter, "_create_charge", broken)
    ctx, integration_id = task_ctx(scene.organization), uuid.UUID(scene.integration_id)
    with tenant_scope(ctx):
        lock = lock_integration_for_new_charge(ctx, integration_id)
        with (
            pytest.raises(ProviderUnknown) as raised,
            provider_session(
                ctx, integration_id, operation=Operation.CREATE_CHARGE, new_charge=lock
            ) as adapter,
        ):
            adapter.create_charge(make_request())

    assert SpyAdapter.received == [scene.old, scene.old]
    assert "integrations.provider_alert" in scene.watch.messages()
    assert raised.value.__context__ is None
    assert raised.value.__cause__ is None
    scene.assert_no_leak()


# --- AC-INT-08: the tables ---


def test_AC_INT_08_no_plaintext_after_replace(scene: Scene) -> None:
    def row() -> tuple[str, bytes, int]:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT row_to_json(c)::text, ciphertext, version"
                " FROM integrations_credentialset c WHERE integration_id = %s",
                [scene.integration_id],
            )
            [(text, ciphertext, version)] = cursor.fetchall()
        return text, bytes(ciphertext), version

    scene.created()
    before = row()
    scene.same_account()
    assert _replace(scene).status_code == 200
    after = row()

    assert (before[2], after[2]) == (1, 2)
    assert before[1] != after[1]
    values = [*scene.old.values(), *scene.new.values()]
    stored = {"old row": before[0], "new row": after[0], "every table": database_text()}
    raw = {"old blob": before[1].decode("latin-1"), "new blob": after[1].decode("latin-1")}
    assert_clean({**stored, **raw}, *values)
    assert str(scene.integration_id) in stored["every table"]
    # The blob does hold the new set: it opens to it and to nothing else.
    credentials = scene.resolve().credentials
    assert {name: credentials.get(name) for name in credentials.names()} == scene.new


# --- The search itself ---


def test_RNF_INT_01_search_finds_a_secret_in_any_form() -> None:
    secret = new_set()["webhook_secret"]
    core = core_of(secret)
    forms = [secret, repr(secret), json.dumps(secret), quote(secret), secret.encode().hex()]
    forms += [core[:8], core[-8:], core[12:20], core.upper(), repr(secret.encode())]
    forms += [base64.b64encode(f"{'u' * n}:{secret}".encode()).decode() for n in range(3)]
    forms += [base64.urlsafe_b64encode(secret.encode()).decode()]
    for form in forms:
        assert leaks(f"antes {form} después", secret) == [secret]
    # Two random cores share 8 letters once in some 9000 times: the other one must not.
    other = next(text for text in iter(new_core, "") if not needles(text) & needles(core))
    assert leaks(f"{uuid.uuid4()} {other} fake-acct-0123", secret) == []


@pytest.mark.parametrize("size", [4, 5, 7])
def test_RNF_INT_01_search_finds_a_mask_but_not_a_chance_match(size: int) -> None:
    secret = new_set()["api_token"]
    core = core_of(secret)
    first, last = core[:size], core[-size:]
    masks = [f"****{last}", f"fake-{first}...", f"{first}…{last}", last, f"xxxx{last}"]
    masks += [json.dumps(f"••••{last}"), repr(f"\x04{last}")]
    for mask in masks:
        assert leaks(f"antes {mask} después", secret) == [secret], mask
    # The same letters inside a longer word, as in a random token, are not a piece of the secret.
    for word in (f"aB3{last}", f"{first}9f", f"aB3{first}9f"):
        assert leaks(f"antes {word} después", secret) == []


def test_RNF_INT_01_search_looks_at_the_cache(scene: Scene) -> None:
    scene.created()
    cache.set("hint", {"last": scene.old["api_token"][-4:]})

    with pytest.raises(AssertionError, match=r"leaked in: cache$"):
        scene.assert_no_leak()
