"""Completeness of SPEC-04's audit (T-INT-42; AC-INT-23, RN-INT-17, RNF-INT-03, design.md §6.4).

The pattern of ``tests/tenancy/test_audit_triggers.py``: one test per action of the catalog. Its
trigger is in ``AUDIT_TRIGGERS`` and driving it emits that action once, with actor, organization,
the affected integration, link or register, the date in UTC and the ``metadata`` of design.md §6.4.
``DRIVERS`` covers the catalog exactly: an action without a way to reach it, or a driver left over,
fails. ``OTHER_SOURCES`` are the functions that emit an action whose entry is another one's.

No event carries a value: the credentials are random ones that go through the real cipher
(``security/leaks.py`` searches for any piece of them), and neither does the webhook route key, a
new name nor a configuration value show up. The routes are in
``tests/cross_tenant/test_integrations_routes.py``.
"""

from __future__ import annotations

import pkgutil
import uuid
from collections.abc import Callable, Iterator
from dataclasses import asdict
from datetime import timedelta
from importlib import import_module
from typing import Any

import pytest
import structlog
from django.utils import timezone
from pytest_django.fixtures import Settings as SettingsWrapper
from rest_framework.exceptions import APIException

from apps.common.audit.port import AuditActor, AuditActorKind, get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import UserActor
from apps.common.tenancy.current import tenant_scope
from apps.integrations import services
from apps.integrations.domain.audit_events import ORGANIZATION_EVENTS
from apps.integrations.domain.audit_events import IntegrationsAuditAction as Action
from apps.integrations.engine import ErrorReason, Operation
from apps.integrations.models import BranchLink, CashRegister, CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services import branch_links, cash_registers
from apps.integrations.services.audit import AUDIT_TRIGGERS, Trigger
from apps.integrations.services.create_branch_link import create_branch_link
from apps.integrations.services.create_cash_register import create_cash_register
from apps.integrations.services.create_integration import create_integration
from apps.integrations.services.integration_lifecycle import (
    deactivate_integration,
    disconnect_integration,
    reactivate_with_credentials,
)
from apps.integrations.services.test_connection import run_manual_connection_test
from apps.tenancy.services.platform_org import Operator
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import CONFIGURATION_V1, MIGRATED_ADAPTER
from tests.integrations.security.leaks import assert_clean, new_set
from tests.integrations.services.test_manual_connection_test import (
    CONNECTION,
    admin_of,
    connected,
    unreachable,
)
from tests.integrations.services.test_reencrypt import K1, K2, use_keyring
from tests.integrations.test_branch_link_constraints import new_branch
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

OPERATOR = Operator(email="ops@hub.test", os_user="deploy")
VISIBLE = ("Cuenta Nueva", "Etiqueta Nueva", "Caja Nueva")  # values the events must not repeat


def every_service() -> None:
    """The registry is only whole once every module of ``services`` was imported."""
    for info in pkgutil.iter_modules(services.__path__):
        import_module(f"{services.__name__}.{info.name}")


every_service()


class Scene:
    """Organization A, an admin of it and what the services create, each with real credentials."""

    def __init__(self, sink: RecordingSink, settings: SettingsWrapper) -> None:
        self.sink, self.settings = sink, settings
        self.org = new_org("A")
        self.ctx = admin_of(self.org)
        self.secrets: list[str] = []

    def call(self, function: Trigger, *args: Any, **kwargs: Any) -> Any:
        with tenant_scope(self.ctx):
            return function(self.ctx, *args, **kwargs)

    def fire(self, trigger: Trigger, *args: Any, refused: bool = False, **kwargs: Any) -> Any:
        """The call under test: what the setup emitted is forgotten."""
        self.sink.clear()
        if not refused:
            return self.call(trigger, *args, **kwargs)
        with pytest.raises(APIException):
            self.call(trigger, *args, **kwargs)
        return None

    def credentials(self) -> dict[str, str]:
        made = new_set()
        self.secrets += made.values()
        return made

    def new_integration(self) -> dict[str, Any]:
        body = {"provider_code": "fake", "name": "Cuenta 1", "environment": "test"}
        return {**body, "credentials": self.credentials()}

    def integration(self) -> Integration:
        made: Integration = self.call(create_integration, **self.new_integration()).integration
        return made

    def disconnected(self) -> Integration:
        integration = self.integration()
        self.call(disconnect_integration, integration.pk)
        return integration

    def new_link(self) -> dict[str, Any]:
        ids = {"branch_id": new_branch(self.org).pk, "integration_id": self.integration().pk}
        return {**ids, "store_mode": "create", "data": {"location": "Centro"}}

    def link(self) -> BranchLink:
        made: BranchLink = self.call(create_branch_link, **self.new_link())
        return made

    def new_register(self) -> dict[str, Any]:
        link = self.link()
        ids = {"branch_id": link.branch_id, "integration_id": link.integration_id}
        return {**ids, "name": "Caja 1", "mode": "create"}

    def register(self) -> CashRegister:
        made: CashRegister = self.call(create_cash_register, **self.new_register())
        return made


# A driver sets up its scene, fires the trigger and gives back the entity the event must name:
# (its key in ``metadata``, its id), or ``None`` for the event of the organization.
Entity = tuple[str, uuid.UUID] | None
Driver = Callable[[Scene, Trigger], Entity]


# --- integration.* -------------------------------------------------------------------------------


def _created(scene: Scene, trigger: Trigger) -> Entity:
    created = scene.fire(trigger, **scene.new_integration())
    return "integration_id", created.integration.pk


def _updated(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.integration()
    name, label, _ = VISIBLE
    scene.fire(trigger, integration.pk, {"name": name, "configuration": {"statement_label": label}})
    return "integration_id", integration.pk


def _replaced(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.integration()
    world.script(CONNECTION, connected(str(integration.account_id)))
    scene.fire(trigger, integration.pk, credentials=scene.credentials())
    return "integration_id", integration.pk


def _on_integration(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.integration()
    scene.fire(trigger, integration.pk)
    return "integration_id", integration.pk


def _reactivated(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.integration()
    scene.call(deactivate_integration, integration.pk)
    scene.fire(trigger, integration.pk)
    return "integration_id", integration.pk


def _reactivated_with_credentials(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.disconnected()
    world.script(CONNECTION, connected(str(integration.account_id)))
    scene.fire(trigger, integration.pk, credentials=scene.credentials())
    return "integration_id", integration.pk


def _provider_refused(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.integration()
    stored = CredentialSet.objects.unscoped(PLATFORM).get(integration_id=integration.pk)
    scene.fire(
        trigger,
        integration.pk,
        credential_set_id=stored.pk,
        version=stored.version,
        reason=ErrorReason.PROVIDER_AUTH_ERROR,
        operation=Operation.GET_CHARGE,
    )
    return "integration_id", integration.pk


def _test_changed_the_status(scene: Scene, trigger: Trigger) -> Entity:
    integration = scene.integration()
    world.script(CONNECTION, unreachable(ErrorReason.TIMEOUT))
    scene.fire(trigger, integration.pk)
    return "integration_id", integration.pk


def _reencrypted(scene: Scene, trigger: Trigger) -> Entity:
    """By the operator's command, outside any tenant."""
    use_keyring(scene.settings, "k1", k1=K1)
    scene.integration()
    use_keyring(scene.settings, "k2", k1=K1, k2=K2)
    scene.sink.clear()
    trigger(OPERATOR)
    return None


def _field_data_migrated(scene: Scene, trigger: Trigger) -> Entity:
    """By the operator's command: a configuration of version 1 of the adapter in version 3."""
    stored = Integration.objects.unscoped(PLATFORM).filter(pk=scene.integration().pk)
    stored.update(provider_code=MIGRATED_ADAPTER.provider_code, configuration={**CONFIGURATION_V1})
    with registry_override(FakeAdapter, MIGRATED_ADAPTER):
        scene.sink.clear()
        trigger(OPERATOR)
    return None


def _refused_on_integration(scene: Scene, trigger: Trigger) -> Entity:
    """``invalid_transition``: an active one is not reactivated (RN-INT-18)."""
    integration = scene.integration()
    scene.fire(trigger, integration.pk, refused=True)
    return "integration_id", integration.pk


# --- branch_link.* and cash_register.* -----------------------------------------------------------


def _link_created(scene: Scene, trigger: Trigger) -> Entity:
    return "branch_link_id", scene.fire(trigger, **scene.new_link()).pk


def _on_link(*, active: bool = True, refused: bool = False) -> Driver:
    def drive(scene: Scene, trigger: Trigger) -> Entity:
        link = scene.link()
        if not active:
            scene.call(branch_links.deactivate_link, link.pk)
        scene.fire(trigger, link.pk, refused=refused)
        return "branch_link_id", link.pk

    return drive


def _register_created(scene: Scene, trigger: Trigger) -> Entity:
    return "cash_register_id", scene.fire(trigger, **scene.new_register()).pk


def _register_updated(scene: Scene, trigger: Trigger) -> Entity:
    register = scene.register()
    scene.fire(trigger, register.pk, {"name": VISIBLE[2]})
    return "cash_register_id", register.pk


def _on_register(*, active: bool = True, refused: bool = False) -> Driver:
    def drive(scene: Scene, trigger: Trigger) -> Entity:
        register = scene.register()
        if not active:
            scene.call(cash_registers.deactivate, register.pk)
        scene.fire(trigger, register.pk, refused=refused)
        return "cash_register_id", register.pk

    return drive


DRIVERS: dict[Action, Driver] = {
    Action.INTEGRATION_CREATED: _created,
    Action.INTEGRATION_UPDATED: _updated,
    Action.INTEGRATION_CREDENTIALS_REPLACED: _replaced,
    Action.INTEGRATION_DEACTIVATED: _on_integration,
    Action.INTEGRATION_REACTIVATED: _reactivated,
    Action.INTEGRATION_DISCONNECTED: _on_integration,
    Action.INTEGRATION_CONNECTION_STATUS_CHANGED: _provider_refused,
    Action.INTEGRATION_WEBHOOK_KEY_REGENERATED: _on_integration,
    Action.INTEGRATION_CREDENTIALS_REENCRYPTED: _reencrypted,
    Action.INTEGRATION_FIELD_DATA_MIGRATED: _field_data_migrated,
    Action.CASH_REGISTER_CREATED: _register_created,
    Action.CASH_REGISTER_UPDATED: _register_updated,
    Action.CASH_REGISTER_DEACTIVATED: _on_register(),
    Action.CASH_REGISTER_REACTIVATED: _on_register(active=False),
    Action.BRANCH_LINK_CREATED: _link_created,
    Action.BRANCH_LINK_DEACTIVATED: _on_link(),
    Action.BRANCH_LINK_REACTIVATED: _on_link(active=False),
    Action.TRANSITION_REJECTED: _refused_on_integration,
}
_CHANGED, _REJECTED = Action.INTEGRATION_CONNECTION_STATUS_CHANGED, Action.TRANSITION_REJECTED
OTHER_SOURCES: list[tuple[Action, Trigger, Driver]] = [
    (_CHANGED, run_manual_connection_test, _test_changed_the_status),
    (_CHANGED, reactivate_with_credentials, _reactivated_with_credentials),
    (Action.INTEGRATION_REACTIVATED, reactivate_with_credentials, _reactivated_with_credentials),
    (_REJECTED, branch_links.reactivate_link, _on_link(refused=True)),
    (_REJECTED, cash_registers.reactivate, _on_register(refused=True)),
]
# What design.md §6.4 says each event carries besides the entity.
METADATA: dict[Action, set[str]] = {
    Action.INTEGRATION_UPDATED: {"changed_fields"},
    Action.INTEGRATION_CREDENTIALS_REPLACED: {"version"},
    Action.INTEGRATION_REACTIVATED: {"with_new_credentials"},
    _CHANGED: {"from_status", "to_status", "reason", "origin", "operation"},
    Action.INTEGRATION_CREDENTIALS_REENCRYPTED: {"count", "from_key_ids", "to_key_id"},
    Action.INTEGRATION_FIELD_DATA_MIGRATED: {"provider_code", "count", "to_version"},
    Action.CASH_REGISTER_CREATED: {"origin"},
    Action.BRANCH_LINK_CREATED: {"store_origin"},
    _REJECTED: {"entity", "entity_id", "status", "event"},
}


@pytest.fixture(autouse=True)
def fake_provider(settings: SettingsWrapper) -> Iterator[None]:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """As ``services/test_manual_connection_test.py``: no logger cached before other suites."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def scene(settings: SettingsWrapper) -> Iterator[Scene]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield Scene(sink, settings)
    sink.clear()


def actor_of(action: Action, trigger: Trigger, scene: Scene) -> AuditActor:
    """The operator's commands, the system reports a real operation (Q-409); a person the rest."""
    if action in ORGANIZATION_EVENTS:
        return AuditActor.platform_operator(OPERATOR.email)
    if trigger is AUDIT_TRIGGERS[_CHANGED]:
        return AuditActor(kind=AuditActorKind.SYSTEM, name="provider_auth_error")
    assert isinstance(scene.ctx.actor, UserActor)
    return AuditActor(kind=AuditActorKind.USER, id=scene.ctx.actor.user_id)


def check(scene: Scene, action: Action, trigger: Trigger, driver: Driver) -> None:
    start = timezone.now()

    entity = driver(scene, trigger)

    events = [event for event in scene.sink.events if event.action == action]
    assert len(events) == 1, f"{trigger.__qualname__} emitted {scene.sink.events}, not one {action}"
    [event] = events
    assert event.actor == actor_of(action, trigger, scene)
    assert event.organization_id == scene.org.id
    assert event.occurred_at.utcoffset() == timedelta(0)
    assert start <= event.occurred_at <= timezone.now()
    if entity is not None:
        assert event.metadata[entity[0]] == str(entity[1])
    assert METADATA.get(action, set()) <= event.metadata.keys()
    text = repr([asdict(event) for event in scene.sink.events])
    assert_clean({"events": text}, *scene.secrets)
    keys = Integration.objects.unscoped(PLATFORM).values_list("webhook_route_key", flat=True)
    assert [value for value in (*keys, *VISIBLE) if value in text] == []


def test_AC_INT_23_drivers_and_triggers_cover_the_catalog() -> None:
    assert set(DRIVERS) == set(Action)
    assert set(AUDIT_TRIGGERS) == set(Action)


@pytest.mark.parametrize("action", [pytest.param(action, id=action.value) for action in Action])
def test_AC_INT_23_every_action_has_trigger_without_secrets(action: Action, scene: Scene) -> None:
    trigger = AUDIT_TRIGGERS.get(action)
    assert trigger is not None, f"{action} has no trigger in AUDIT_TRIGGERS"
    driver = DRIVERS.get(action)
    assert driver is not None, f"{action} has no driver in this test"

    check(scene, action, trigger, driver)


@pytest.mark.parametrize(
    ("action", "source", "driver"),
    [pytest.param(*row, id=f"{row[0]}-{row[1].__name__}") for row in OTHER_SOURCES],
)
def test_AC_INT_23_every_other_source_of_an_action_audits_it(
    action: Action, source: Trigger, driver: Driver, scene: Scene
) -> None:
    check(scene, action, source, driver)
