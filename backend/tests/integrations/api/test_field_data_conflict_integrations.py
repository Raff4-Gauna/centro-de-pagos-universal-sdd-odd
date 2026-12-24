"""``409 field_data_outdated`` where the API builds the provider's context (AC-INT-49, Q-457 a)).

design.md §12.4 ("Respuesta por HTTP"): when the stored data of an integration can't be carried to
the adapter's current schema version, each operation that needs its context answers ``409
field_data_outdated`` with a fixed ``detail``, never ``500``. It still fails closed: nothing
written, no audit event, nothing decrypted, no call to the adapter, and the same
``field_data_outdated`` log. Here the four routes of an integration (the connection test,
replacing its credentials, reactivating a disconnected one with a new set, the Stores of the
provider) and that the conflict chains nothing; the routes of links and registers, the precedence,
what does not change, the contract and the leak check are ``test_field_data_conflict_links.py``.
Values are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, MutableMapping
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common import feature_flags
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.current import tenant_scope
from apps.identity.models import User
from apps.integrations.domain.field_data import FieldDataOutdated
from apps.integrations.engine import Capability, FieldSchema, FieldSection
from apps.integrations.errors import FieldDataOutdatedConflict, field_data_refused
from apps.integrations.models import BranchLink, CashRegister, CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services import (
    integration_lifecycle,
    provider_lookup,
    replace_credentials,
    resolve_context,
)
from apps.integrations.services import test_connection as connection_test
from apps.integrations.services.provider_resources import provider_refusals
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import (
    CONFIGURATION_V1,
    CONFIGURATION_V3,
    MIGRATED_ADAPTER,
    MIGRATED_SCHEMA,
    MIGRATIONS,
    RAISING_ADAPTER,
)
from tests.integrations.api.test_webhook_key_regenerate import member, no_cached_loggers, recorded
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.integrations.services.test_resolve_context import new_integration
from tests.integrations.test_integration_constraints import DISCONNECTED
from tests.tenancy.api.probe import PLATFORM, as_member, new_org

pytestmark = pytest.mark.django_db

__all__ = ["no_cached_loggers", "recorded"]

INTEGRATIONS = "/api/integrations/"
OUTDATED = "integrations.field_data_outdated"
CODE, TITLE = "field_data_outdated", "Datos de la integración desactualizados"
DETAIL = (
    "Los datos guardados de esta integración no son compatibles con la versión actual del "
    "proveedor. Editá la configuración de la integración y guardala; si el aviso sigue, reemplazá "
    "sus credenciales."
)
NAME, OTHER = "Cuenta 1", "Cuenta 2"
NEW_SET = {"api_token": "fake-juego-nuevo-62"}
# The adapter in version 3 without POS_MANAGEMENT: links and registers by hand (Q-438 a)).
BY_HAND_ADAPTER = fake_adapter_class(
    provider_code="fake_migrated_by_hand",
    capabilities=FakeAdapter.capabilities - {Capability.POS_MANAGEMENT},
    field_schema=FieldSchema(
        credentials=MIGRATED_SCHEMA.credentials,
        configuration=MIGRATED_SCHEMA.configuration,
        branch_link=(),
        version=MIGRATED_SCHEMA.version,
    ),
    field_migrations=MIGRATIONS,
)
ADAPTERS = (MIGRATED_ADAPTER, RAISING_ADAPTER, BY_HAND_ADAPTER)


@pytest.fixture(autouse=True)
def outdated_registered(
    settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """The fake and the adapters in version 3, enabled; an empty world and the whole quota."""
    flags = {provider_flag(adapter.provider_code): True for adapter in ADAPTERS}
    for flag in flags:
        monkeypatch.setitem(feature_flags.REGISTRY, flag, "test only")
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, **flags}
    world.reset()
    cache.clear()
    with registry_override(FakeAdapter, *ADAPTERS):
        yield
    world.reset()
    cache.clear()


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Each set the resolution decrypts."""
    calls: list[object] = []
    real = resolve_context.open_sealed

    def spy(*args: Any) -> dict[str, str]:
        calls.append(args)
        return real(*args)

    monkeypatch.setattr(resolve_context, "open_sealed", spy)
    return calls


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def outdated(
    integration: Integration, adapter: type[FakeAdapter] = MIGRATED_ADAPTER
) -> Integration:
    """Its configuration can't be carried: newer than the adapter, or a step that raises."""
    version = 1 if adapter is RAISING_ADAPTER else MIGRATED_SCHEMA.version + 1
    rows = Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk)
    rows.update(
        provider_code=adapter.provider_code,
        configuration=dict(CONFIGURATION_V1),
        field_schema_version=version,
    )
    return rows.get()


def state(organization: Organization) -> list[list[Any]]:
    """Every row of the organization that an operation could write."""
    models: tuple[Any, ...] = (Integration, CredentialSet, BranchLink, CashRegister)
    return [
        list(model.objects.unscoped(PLATFORM).filter(organization_id=organization.id).values())
        for model in models
    ]


def calls() -> list[Any]:
    return [record.operation for record in world.operations]


def owner_of(organization: Organization) -> User:
    return member(organization, Role.OWNER)


def send(
    client: Client, method: str, path: str, user: User, organization: Organization, body: Any = None
) -> Any:
    headers = as_member(user, organization.id)
    if body is None:
        return getattr(client, method)(path, headers=headers)
    return getattr(client, method)(
        path, data=body, content_type="application/json", headers=headers
    )


def probe(client: Client, user: User, organization: Organization, integration: Any) -> Any:
    return send(
        client, "post", f"{INTEGRATIONS}{integration.pk}/test-connection/", user, organization
    )


def replace(
    client: Client, user: User, organization: Organization, integration: Any, body: Any = None
) -> Any:
    path = f"{INTEGRATIONS}{integration.pk}/credentials/"
    return send(client, "put", path, user, organization, body or {"credentials": dict(NEW_SET)})


def reactivate(
    client: Client, user: User, organization: Organization, integration: Any, body: Any = None
) -> Any:
    path = f"{INTEGRATIONS}{integration.pk}/reactivate/"
    return send(client, "post", path, user, organization, body)


def stores(client: Client, user: User, organization: Organization, integration: Any) -> Any:
    path = f"{INTEGRATIONS}{integration.pk}/provider-stores/"
    return send(client, "get", path, user, organization)


def disconnected(organization: Organization) -> Integration:
    return new_integration(organization, OTHER, **DISCONNECTED)


def assert_conflict(response: Any) -> None:
    """``409 field_data_outdated``, its fixed text and nothing else."""
    assert response.status_code == 409
    assert response["Content-Type"].startswith("application/problem+json")
    body = response.json()
    assert (body["code"], body["title"], body["detail"]) == (CODE, TITLE, DETAIL)
    assert not {"reason", "errors"} & body.keys()


def check_refused(
    organization: Organization,
    run: Callable[[], Any],
    recorded: RecordingSink,
    opened: list[object],
) -> list[MutableMapping[str, Any]]:
    """AC-INT-49 by HTTP: the conflict, and no row, event, decryption nor call; its logs."""
    before = state(organization)
    recorded.clear()
    world.operations.clear()

    with capture_logs() as logs:
        response = run()

    assert_conflict(response)
    assert (state(organization), recorded.events, opened, calls()) == (before, [], [], [])
    outdated_logs = [entry for entry in logs if entry["event"] == OUTDATED]
    assert outdated_logs
    assert {entry["log_level"] for entry in outdated_logs} == {"error"}
    return logs


# --- AC-INT-49: the four routes of an integration ---


def test_AC_INT_49_test_connection_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    integration, user = outdated(new_integration(org_a, NAME)), owner_of(org_a)
    check_refused(org_a, lambda: probe(client, user, org_a, integration), recorded, opened)


def test_AC_INT_49_replace_credentials_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    integration, user = outdated(new_integration(org_a, NAME)), owner_of(org_a)
    check_refused(org_a, lambda: replace(client, user, org_a, integration), recorded, opened)


def test_AC_INT_49_reactivate_with_credentials_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    integration, user = outdated(disconnected(org_a)), owner_of(org_a)
    body = {"credentials": dict(NEW_SET)}
    check_refused(
        org_a, lambda: reactivate(client, user, org_a, integration, body), recorded, opened
    )


def test_AC_INT_49_provider_stores_answers_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    integration, user = outdated(new_integration(org_a, NAME)), owner_of(org_a)
    check_refused(org_a, lambda: stores(client, user, org_a, integration), recorded, opened)


def test_AC_INT_49_only_public_fields_outdated_answer_field_data_outdated(
    client: Client, org_a: Organization, recorded: RecordingSink, opened: list[object]
) -> None:
    """A sound configuration and a set whose public data can't be carried: the same ``409``."""
    integration, user = new_integration(org_a, NAME), owner_of(org_a)
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        provider_code=MIGRATED_ADAPTER.provider_code,
        configuration=dict(CONFIGURATION_V3),
        field_schema_version=MIGRATED_SCHEMA.version,
    )
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).update(
        field_schema_version=MIGRATED_SCHEMA.version + 1
    )
    logs = check_refused(org_a, lambda: probe(client, user, org_a, integration), recorded, opened)
    sections = {entry["section"] for entry in logs if entry["event"] == OUTDATED}
    assert sections == {"credentials"}


# --- design.md §12.4: raised outside the except block (C-06) ---


def _refused_by_context_manager() -> None:
    with field_data_refused():
        raise FieldDataOutdated(FieldSection.CONFIGURATION, 4, 3, "newer_than_adapter")


def _refused_by_provider_refusals() -> None:
    with provider_refusals():
        raise FieldDataOutdated(FieldSection.CONFIGURATION, 4, 3, "newer_than_adapter")


def _services(organization: Organization) -> list[Callable[[], Any]]:
    ctx = admin_of(organization)
    active, gone = (
        outdated(new_integration(organization, NAME)),
        outdated(disconnected(organization)),
    )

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
        run(lambda: provider_lookup.list_provider_stores(ctx, active.pk)),
    ]


def _while_handling(run: Callable[[], Any]) -> FieldDataOutdatedConflict:
    """The conflict ``run`` raises while another exception is being handled."""
    try:
        raise KeyError(uuid.uuid4().hex)
    except KeyError:
        try:
            run()
        except FieldDataOutdatedConflict as conflict:
            return conflict
    pytest.fail("no conflict")


def test_Q_457_conflict_is_not_chained(org_a: Organization) -> None:
    """Neither ``__cause__`` nor ``__context__`` keeps ``FieldDataOutdated``, also mid-handling."""
    runs = [_refused_by_context_manager, _refused_by_provider_refusals, *_services(org_a)]
    for run in runs:
        with pytest.raises(FieldDataOutdatedConflict) as caught:
            run()
        assert (caught.value.__cause__, caught.value.__context__) == (None, None)
        handling = _while_handling(run)
        assert (handling.__cause__, handling.__context__) == (None, None)


def test_Q_457_other_errors_pass_through_unchanged() -> None:
    """Only ``FieldDataOutdated`` is translated; the rest leaves the block as it came."""
    error = ValueError("fake-otro-error")
    with pytest.raises(ValueError, match="fake-otro-error") as caught, field_data_refused():
        raise error
    assert caught.value is error
    with field_data_refused():
        pass  # nothing raised: nothing to translate
