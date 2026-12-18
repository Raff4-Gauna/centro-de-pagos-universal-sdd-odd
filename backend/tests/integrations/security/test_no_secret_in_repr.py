"""No object of the module shows a credential in its text (T-INT-41; AC-INT-07, RNF-INT-01, C-06).

``repr`` and ``str`` end in logs, error reports and debuggers. The objects are real ones that hold
the secret: those alive in the module's own frames while a set is tested and sealed (so a new DTO
is covered without naming it), and those of a resolution. Of an exception, its whole rendered
traceback counts, with the causes and contexts it drags. ``CredentialDecryptError`` and the
keyring have their own tests (``domain/test_credential_cipher.py``, ``domain/test_keyring.py``).
"""

from __future__ import annotations

import copy
import json
import pickle
import sys
import traceback
import uuid
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

import pytest

from apps.common.authz.roles import Role
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.credential_cipher import Sealed, seal
from apps.integrations.domain.field_validation import validate_section
from apps.integrations.engine import Credentials, ProviderAuthError
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.credentials import stored_credentials
from apps.integrations.services import writes
from apps.integrations.services.create_integration import create_integration
from apps.integrations.services.integration_lifecycle import reactivate_with_credentials
from apps.integrations.services.replace_credentials import replace_credentials
from tests.integrations.security.leaks import SpyAdapter, assert_clean, new_core
from tests.integrations.security.scene import CONNECTION, Scene
from tests.integrations.services.test_resolve_context import task_ctx
from tests.tenancy.api.probe import PLATFORM
from tests.tenancy.locking import add_member, user_ctx

pytestmark = pytest.mark.django_db

MODULE = "apps.integrations"


def texts_of(value: object) -> dict[str, str]:
    """What printing ``value`` shows, also inside a container or an f-string."""
    name = type(value).__name__
    return {f"repr({name})": repr([value]), f"str({name})": f"{value} {value!s}"}


def rendered(error: BaseException) -> dict[str, str]:
    """The text, the attributes and the traceback of ``error`` and of what it is chained to."""
    places = {"traceback": "".join(traceback.format_exception(error))}
    pending: list[BaseException | None] = [error]
    while pending:
        link = pending.pop()
        if link is None:
            continue
        places |= texts_of(link)
        places[f"attributes of {type(link).__name__}"] = f"{link.args} {vars(link)}"
        pending += [link.__cause__, link.__context__]  # also one that ``from None`` hides
    return places


def in_flight() -> list[object]:
    """The objects of the module alive in the frames of the module that called this."""
    found: dict[int, object] = {}
    frame = sys._getframe(1)
    while frame is not None:
        if str(frame.f_globals.get("__name__")).startswith(MODULE):
            for value in frame.f_locals.values():
                if isinstance(value, SpyAdapter) or type(value).__module__.startswith(MODULE):
                    found[id(value)] = value
        frame = frame.f_back  # type: ignore[assignment]
    return list(found.values())


def _send(scene: Scene, action: str) -> Any:
    body = {"credentials": scene.new}
    if action == "create":
        return scene.create(**body, name="Cuenta 2")
    if action == "link":
        return scene.link()
    if action in {"register", "pos"}:
        link = scene.link().json()
        return scene.register(link) if action == "register" else scene.pos(link)
    if action == "reactivate":
        scene.on("disconnect/", {})
        scene.same_account()
        return scene.on("reactivate/", body)
    scene.same_account()
    return (
        scene.on("test-connection/") if action == "test" else scene.on("credentials/", body, "put")
    )


# A session holds the context in its suspended generator: there the frames have the request.
HOLDERS = {"link": "EnsureStore", "register": "EnsurePos", "pos": "ProviderRef"}


@pytest.mark.parametrize(
    "action", ["create", "replace", "test", "reactivate", "link", "register", "pos"]
)
def test_AC_INT_07_no_object_in_flight_shows_the_secret(
    scene: Scene, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    scene.created()
    places: dict[str, str] = {}

    def keep(value: object) -> None:
        for name, text in texts_of(value).items():
            places[name] = places.get(name, "") + text  # two objects of one class count

    def look() -> None:
        for value in in_flight():
            keep(value)

    def remember(self: SpyAdapter) -> None:
        look()

    def sealing(*args: Any) -> Sealed:
        look()
        sealed = seal(*args)
        keep(sealed)
        return sealed

    monkeypatch.setattr(SpyAdapter, "remember", remember)
    monkeypatch.setattr(writes, "seal", sealing)
    assert _send(scene, action).status_code in {200, 201}

    # The frames were those of the path: the adapter with its context, and the sealed set if any.
    holder = f"repr({HOLDERS.get(action, 'IntegrationContext')})"
    assert {"repr(SpyAdapter)", holder} <= places.keys()
    assert ("repr(Sealed)" in places) is (action not in {"test", *HOLDERS})
    assert_clean(places, *scene.old.values(), *scene.new.values())


def test_RNF_INT_01_create_body_does_not_show_the_configuration(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A secret typed in a field of ``configuration`` is stored; a traceback must not add to it."""
    bodies: list[Any] = []
    misplaced = new_core()[:20]

    def remember(self: SpyAdapter) -> None:
        bodies.extend(value for value in in_flight() if type(value).__name__ == "_Body")

    monkeypatch.setattr(SpyAdapter, "remember", remember)
    configuration = {"statement_label": misplaced}
    assert scene.create(credentials=scene.old, configuration=configuration).status_code == 201

    [body] = bodies
    assert body.configuration["statement_label"] == misplaced
    assert all(misplaced not in text for text in texts_of(body).values())


def test_AC_INT_07_resolved_objects_do_not_show_the_secret(scene: Scene) -> None:
    scene.created()
    ctx = task_ctx(scene.organization)
    with tenant_scope(ctx):
        stored = stored_credentials(ctx, uuid.UUID(scene.integration_id))
    context = scene.resolve()
    assert context.credentials.get("api_token") == scene.old["api_token"]
    [row] = CredentialSet.objects.unscoped(PLATFORM).all()
    [integration] = Integration.objects.unscoped(PLATFORM).all()
    section = validate_section(SpyAdapter.field_schema.credentials, scene.old)
    assert dict(section.values) == scene.old

    places: dict[str, str] = {}
    adapter = SpyAdapter(context)
    for value in (context, context.credentials, adapter, stored, stored.sealed, row, section):
        places |= texts_of(value)
    places |= texts_of(integration)
    places["attributes of the adapter"] = repr(vars(adapter))
    for model in (row, integration):
        places[f"attributes of {type(model).__name__}"] = repr(vars(model))
        places[f"pickle of {type(model).__name__}"] = pickle.dumps(model).decode("latin-1")
    places["pickle of StoredCredentials"] = pickle.dumps(stored).decode("latin-1")
    assert_clean(places, *scene.old.values())


SERIALIZE: dict[str, Callable[[Any], object]] = {
    "pickle": pickle.dumps,
    "json": json.dumps,
    "copy": copy.deepcopy,
}


@pytest.mark.parametrize("how", SERIALIZE)
def test_AC_INT_07_resolved_credentials_are_never_serialized(scene: Scene, how: str) -> None:
    scene.created()
    context = scene.resolve()

    for value in (context.credentials, context, SpyAdapter(context)):
        with pytest.raises(TypeError) as raised:
            SERIALIZE[how](value)
        assert_clean(rendered(raised.value), *scene.old.values())
    with pytest.raises(TypeError) as raised:
        asdict(context)
    assert_clean(rendered(raised.value), *scene.old.values())


@pytest.mark.parametrize("cause", ["invalid_field", "auth_invalid"])
@pytest.mark.parametrize("action", ["create", "replace", "reactivate"])
def test_AC_INT_07_refusals_do_not_show_the_secret(scene: Scene, action: str, cause: str) -> None:
    scene.created()
    if action == "reactivate":
        assert scene.on("disconnect/", {}).status_code == 200
    ctx = user_ctx(add_member(scene.organization, "admin-errores", Role.ADMIN))
    integration_id = uuid.UUID(scene.integration_id)
    credentials = dict(scene.new)
    if cause == "invalid_field":
        credentials["api_token"] += "!"
    else:
        world.script(CONNECTION, ProviderAuthError(provider_code="fake"))
    body = {"provider_code": "fake", "name": "Cuenta 2", "environment": "test"}
    run: dict[str, Callable[[], object]] = {
        "create": lambda: create_integration(ctx, **body, credentials=credentials),
        "replace": lambda: replace_credentials(ctx, integration_id, credentials=credentials),
        "reactivate": lambda: reactivate_with_credentials(
            ctx, integration_id, credentials=credentials
        ),
    }

    with tenant_scope(ctx), pytest.raises(Exception) as raised:  # noqa: PT011 - each its own type
        run[action]()

    expected = "ValidationError" if cause == "invalid_field" else "ConnectionTestFailed"
    assert type(raised.value).__name__ == expected
    assert_clean(rendered(raised.value), *scene.new.values())


def test_AC_INT_07_misused_credentials_do_not_show_the_secret(scene: Scene) -> None:
    """The bugs a caller may make with the values at hand: a wrong type, a name that is not one."""
    ids = (uuid.uuid4(), uuid.uuid4())
    mistakes: list[Callable[[], object]] = [
        lambda: Credentials({**scene.old, "api_token": [scene.old["api_token"]]}),  # type: ignore[dict-item]
        lambda: Credentials(list(scene.old.values())),  # type: ignore[arg-type]
        lambda: Credentials(scene.old).get("otro"),
        lambda: seal(get_keyring(), *ids, {"api_token": scene.old["api_token"].encode()}),  # type: ignore[dict-item]
        lambda: seal(get_keyring(), *ids, {"api_token": scene.old["api_token"] * 1000}),
    ]
    for mistake in mistakes:
        with pytest.raises((TypeError, ValueError, KeyError)) as raised:
            mistake()
        assert_clean(rendered(raised.value), *scene.old.values())
