"""Reads carried to the current schema version, never written (RN-INT-28, design.md §12.3).

On the real database, with the adapters of ``tests/fakes/field_migrations.py`` in version 3: the
resolution gives the adapter the version 3 shape and only the secrets the schema declares, the
``PATCH`` compares against the migrated view, and replacing or reactivating tests the new set with
the migrated configuration (AC-INT-47, AC-INT-48). A section that can't be carried fails closed:
nothing decrypted, no adapter, no write, no event, one ``ERROR`` log without values nor field names;
a full ``PATCH`` or a replacement recovers it (AC-INT-49). The detail is
``api/test_field_data_detail.py``. Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
import structlog
from pytest_django.fixtures import Settings as SettingsWrapper
from structlog.testing import capture_logs

from apps.common import feature_flags
from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.credential_cipher import seal
from apps.integrations.domain.field_data import FieldDataOutdated
from apps.integrations.engine import (
    ConnectionResult,
    ConnectionStatus,
    IntegrationContext,
    Operation,
)
from apps.integrations.keyring import get_keyring
from apps.integrations.models import CredentialSet, Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from apps.integrations.services import (
    integration_lifecycle,
    replace_credentials,
    resolve_context,
    writes,
)
from apps.integrations.services.provider_gateway import provider_session
from apps.integrations.services.update_integration import update_integration
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.fakes.field_migrations import (
    CONFIGURATION_V1,
    CONFIGURATION_V3,
    CREDENTIALS_V1,
    CREDENTIALS_V3,
    FLOAT_ADAPTER,
    MIGRATED_ADAPTER,
    RAISING_ADAPTER,
    STEP_MESSAGE,
)
from tests.integrations.services.test_field_data_writes import (
    CODE,
    CURRENT,
    NEW_SET,
    connected,
    row,
    set_of,
    stored_in_v1,
)
from tests.integrations.services.test_lifecycle_deactivate_reactivate import admin_of
from tests.integrations.services.test_resolve_context import secrets_of, task_ctx
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db

OUTDATED = "integrations.field_data_outdated"
RESOLVED = "integrations.context_resolved"
# Every value and field name of the stored and migrated sections: none may reach a log.
NOT_LOGGED = (
    *CONFIGURATION_V1, *CONFIGURATION_V3, *CREDENTIALS_V1, *CREDENTIALS_V3,
    "fake label", "fake-acct", STEP_MESSAGE,
)  # fmt: skip


@pytest.fixture(autouse=True)
def migrated_registered(
    settings: SettingsWrapper, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """The adapter in version 3 and its broken variants, enabled, and an empty provider world."""
    adapters = (MIGRATED_ADAPTER, RAISING_ADAPTER, FLOAT_ADAPTER)
    flags = {provider_flag(adapter.provider_code): True for adapter in adapters}
    for flag in flags:
        monkeypatch.setitem(feature_flags.REGISTRY, flag, "test only")
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, **flags}
    world.reset()
    with registry_override(*adapters):
        yield
    world.reset()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """The services log: a logger cached here would escape ``capture_logs`` in later tests."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def events() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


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


def resolve(organization: Organization, integration: Integration) -> IntegrationContext:
    ctx = task_ctx(organization)
    with tenant_scope(ctx):
        return resolve_context.resolve_integration_context(ctx, integration.pk, operation="probe")


def snapshot(integration: Integration) -> tuple[Any, ...]:
    """The data and versions of the row and its set, and the set's version."""
    stored, credential_set = row(integration), set_of(integration)
    of_set = ("public_fields", "field_schema_version", "secret_field_names", "version")
    in_set = (getattr(credential_set, name) for name in of_set)
    return (stored.configuration, stored.field_schema_version, *in_set)


def change(
    integration: Integration, *, set_fields: dict[str, Any] | None = None, **fields: Any
) -> None:
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(**fields)
    if set_fields:
        CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).update(
            **set_fields
        )


def test_AC_INT_47_resolve_gives_adapter_current_shape_without_writing(
    events: RecordingSink,
) -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization)
    before = snapshot(integration)

    context = resolve(organization, integration)

    assert context.configuration == {**CONFIGURATION_V3, "amount_hint": Decimal("12.50")}
    secrets = secrets_of(integration.name)
    assert {name: context.credentials.get(name) for name in context.credentials.names()} == {
        **CREDENTIALS_V3,
        **secrets,
    }
    assert snapshot(integration) == before
    assert events.events == []


def test_RN_INT_28_context_carries_only_declared_secrets() -> None:
    organization = new_org("A")
    integration = stored_in_v1(organization)
    sealed_secrets = {**secrets_of(integration.name), "retired_secret": "fake-retirado-1"}
    sealed = seal(get_keyring(), organization.id, integration.pk, sealed_secrets)
    change(
        integration,
        set_fields={"ciphertext": sealed.blob, "secret_field_names": sorted(sealed_secrets)},
    )

    context = resolve(organization, integration)

    assert "retired_secret" not in context.credentials.names()
    assert context.credentials.names() == {"account_label", "api_token", "webhook_secret"}


def test_AC_INT_48_patch_equal_to_migrated_view_writes_nothing(events: RecordingSink) -> None:
    organization = new_org("A")
    in_v1 = stored_in_v1(organization)
    # Already current, with an empty optional that the view leaves out.
    current = stored_in_v1(organization, name="Cuenta 2", account_id="fake-acct-otra")
    change(current, configuration={"max_items": 7, "statement_text": ""}, field_schema_version=3)
    before = {integration.pk: snapshot(integration) for integration in (in_v1, current)}
    ctx = admin_of(organization)

    with tenant_scope(ctx):
        update_integration(ctx, in_v1.pk, {"configuration": dict(CONFIGURATION_V3)})
        update_integration(ctx, current.pk, {"configuration": {"max_items": 7}})

    assert {integration.pk: snapshot(integration) for integration in (in_v1, current)} == before
    assert events.events == []


# Each way a section can't be carried to version 3, with the section and kind it fails with.
BROKEN: dict[str, tuple[str, dict[str, Any], str, str]] = {
    "step_raises": (RAISING_ADAPTER.provider_code, {}, "configuration", "step_failed"),
    "float_result": (FLOAT_ADAPTER.provider_code, {}, "configuration", "invalid_result"),
    "unknown_field": (
        CODE,
        {"configuration": {**CONFIGURATION_V3, "unknown_x": 1}, "field_schema_version": 3},
        "configuration",
        "invalid_result",
    ),
    "now_secret": (
        CODE,
        {"set_fields": {"public_fields": {"api_token": "fake-en-claro"}}},
        "credentials",
        "invalid_result",
    ),
    "required_secret_missing": (
        CODE,
        {"set_fields": {"secret_field_names": ["webhook_secret"]}},
        "credentials",
        "invalid_result",
    ),
    "newer_than_adapter": (
        CODE,
        {"field_schema_version": 4},
        "configuration",
        "newer_than_adapter",
    ),
}


def broken(organization: Organization, case: str) -> Integration:
    code, fields, _, _ = BROKEN[case]
    integration = stored_in_v1(organization)
    change(integration, provider_code=code, **fields)
    return row(integration)


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_AC_INT_49_resolve_fails_closed_without_adapter_calls(
    case: str, events: RecordingSink, opened: list[object]
) -> None:
    organization = new_org("A")
    integration = broken(organization, case)
    before = snapshot(integration)
    ctx = task_ctx(organization)

    with (
        tenant_scope(ctx),
        pytest.raises(FieldDataOutdated) as caught,
        provider_session(ctx, integration.pk, operation=Operation.GET_CHARGE),
    ):
        pytest.fail("the adapter was built")

    _, _, section, kind = BROKEN[case]
    assert (caught.value.section.value, caught.value.kind) == (section, kind)
    assert opened == []
    assert snapshot(integration) == before
    assert events.events == []


def test_AC_INT_49_failure_logs_error_without_values_or_field_names() -> None:
    organization = new_org("A")
    integration = broken(organization, "step_raises")

    with capture_logs() as logs, pytest.raises(FieldDataOutdated) as caught:
        resolve(organization, integration)

    outdated = [entry for entry in logs if entry["event"] == OUTDATED]
    assert outdated == [
        {
            "event": OUTDATED,
            "log_level": "error",
            "integration_id": str(integration.pk),
            "provider_code": RAISING_ADAPTER.provider_code,
            "section": "configuration",
            "from_version": 2,  # the step's, not the stored one
            "to_version": 3,
            "stored_version": 1,
            "kind": "step_failed",
            "operation": "resolve",
        }
    ]
    resolved = [entry for entry in logs if entry["event"] == RESOLVED]
    assert [(entry["log_level"], entry["result"]) for entry in resolved] == [
        ("error", "field_data_outdated")
    ]
    said = repr(logs) + str(caught.value) + repr(caught.value)
    assert [text for text in NOT_LOGGED if text in said] == []
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_AC_INT_49_full_patch_or_replace_recovers(events: RecordingSink) -> None:
    organization = new_org("A")
    integration = broken(organization, "newer_than_adapter")
    ctx = admin_of(organization)
    configuration = {"statement_text": "Otro texto", "max_items": 3}

    with tenant_scope(ctx):
        update_integration(ctx, integration.pk, {"configuration": configuration})

    stored = row(integration)
    assert (stored.configuration, stored.field_schema_version) == (configuration, CURRENT)
    assert [event.metadata["changed_fields"] for event in events.events] == [["configuration"]]
    assert resolve(organization, integration).configuration == configuration

    change(integration, set_fields={"field_schema_version": 4})
    with pytest.raises(FieldDataOutdated):
        resolve(organization, integration)
    connected()
    with tenant_scope(ctx):
        replace_credentials.replace_credentials(ctx, integration.pk, credentials=dict(NEW_SET))

    assert set_of(integration).field_schema_version == CURRENT
    assert (
        resolve(organization, integration).credentials.get("account_label") == "fake-cuenta-nueva"
    )


def spy_configurations(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The configuration of each candidate context that replace and reactivate test."""
    seen: list[dict[str, Any]] = []
    real = writes.run_connection_test

    def spy(adapter_cls: Any, candidate: IntegrationContext, **kwargs: Any) -> Any:
        seen.append(dict(candidate.configuration))
        return real(adapter_cls, candidate, **kwargs)

    monkeypatch.setattr(writes, "run_connection_test", spy)
    return seen


def disconnected_in_v1(organization: Organization, model: Integration) -> Integration:
    return stored_in_v1(
        organization,
        name="Cuenta 2",
        account_id="fake-acct-desconectada",
        connection_status="unverified",
        status="disconnected",
        deactivated_at=model.created_at,
        disconnected_at=model.created_at,
    )


def replace_and_reactivate(
    organization: Organization, replaced: Integration, other: Integration
) -> list[Callable[[], Any]]:
    ctx = admin_of(organization)

    def replace() -> Any:
        connected()
        with tenant_scope(ctx):
            return replace_credentials.replace_credentials(
                ctx, replaced.pk, credentials=dict(NEW_SET)
            )

    def reactivate() -> Any:
        status = ConnectionStatus(ConnectionResult.CONNECTED, account_id="fake-acct-desconectada")
        world.script(Operation.TEST_CONNECTION, status)
        with tenant_scope(ctx):
            return integration_lifecycle.reactivate_with_credentials(
                ctx, other.pk, credentials=dict(NEW_SET)
            )

    return [replace, reactivate]


@pytest.mark.parametrize("outdated", [False, True], ids=["migrated", "outdated"])
def test_AC_INT_49_replace_and_reactivate_test_migrated_configuration_or_fail_closed(
    outdated: bool, monkeypatch: pytest.MonkeyPatch, events: RecordingSink
) -> None:
    """AC-INT-47 for the candidate of a new set; AC-INT-49 when the configuration is outdated."""
    organization = new_org("A")
    replaced = stored_in_v1(organization)
    other = disconnected_in_v1(organization, replaced)
    for integration in (replaced, other):
        change(integration, field_schema_version=4 if outdated else 1)
    before = [row(integration).configuration for integration in (replaced, other)]
    seen = spy_configurations(monkeypatch)

    for call in replace_and_reactivate(organization, replaced, other):
        if not outdated:
            call()
            continue
        with capture_logs() as logs, pytest.raises(FieldDataOutdated):
            call()
        kinds = [entry["kind"] for entry in logs if entry["event"] == OUTDATED]
        assert kinds == ["newer_than_adapter"]

    expected = {**CONFIGURATION_V3, "amount_hint": Decimal("12.50")}
    assert seen == ([] if outdated else [expected, expected])
    assert [row(integration).configuration for integration in (replaced, other)] == before
    assert [row(integration).field_schema_version for integration in (replaced, other)] == (
        [4, 4] if outdated else [1, 1]
    )
    if outdated:
        assert (set_of(replaced).version, row(other).status) == (1, "disconnected")
        assert events.events == []
