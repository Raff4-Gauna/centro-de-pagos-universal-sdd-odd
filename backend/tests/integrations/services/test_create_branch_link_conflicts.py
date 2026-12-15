"""What is refused: a pair or a Store already linked, and the provider (T-INT-37; AC-INT-43, 39).

At most one link per ``Branch`` + integration, in any state, and an informed Store reference once
per integration. What is known before the call is refused without calling the provider; the
constraints decide the rest, under a race included (Q-429, Q-432 a), design.md §4.6). An error of
the provider stores nothing and is answered with a closed ``code`` and ``reason`` (§6.2).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import structlog
from django.utils import timezone
from rest_framework.exceptions import APIException
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.integrations.domain.errors import ConnectionTestFailedReason, ProviderRejectedReason
from apps.integrations.domain.external_keys import store_key
from apps.integrations.engine import (
    ErrorReason,
    IntegrationError,
    Operation,
    ProviderAuthError,
    ProviderNotFound,
    ProviderRateLimited,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.models import Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import world
from apps.integrations.services import create_branch_link as service
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_create_branch_link import (
    NAME,
    calls,
    create,
    provider_for,
    provider_store,
    refused,
)
from tests.integrations.services.test_create_branch_link_activity import (
    Creation,
    conflict_of,
    two_parts,
)
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_replace_concurrency import (
    PATIENCE,
    wait_for_a_blocked_backend,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.integrations.test_branch_link_constraints import insert, link_count, new_branch
from tests.tenancy.locking import PLATFORM, new_org

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake_registered() -> Iterator[None]:
    world.reset()
    with registry_override(FakeAdapter):
        yield
    world.reset()


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


@pytest.fixture
def org() -> Organization:
    return new_org("A")


@pytest.mark.parametrize("active", [True, False])
@pytest.mark.parametrize("mode", ["create", "import", "manual", "none"])
def test_AC_INT_43_second_link_conflict(
    org: Organization, recorded: RecordingSink, mode: str, active: bool
) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    state = {} if active else {"is_active": False, "deactivated_at": timezone.now()}
    insert(branch, integration, **state)
    ref = {"store_ref": "STORE-1"} if mode in ("import", "manual") else {}
    with provider_for(mode), pytest.raises(APIException) as error:
        create(ctx, branch, integration, mode, **ref)
    assert refused(error) == (409, "conflict", None)
    assert (calls(), link_count(), recorded.events) == ([], 1, [])


@pytest.mark.parametrize("mode", ["import", "manual"])
def test_RN_INT_23_store_linked_to_another_branch_conflict(org: Organization, mode: str) -> None:
    integration, ctx = new_integration(org, NAME), admin_of(org)
    insert(new_branch(org, "Uno"), integration, store_ref="STORE-1", store_origin="manual")
    with provider_for(mode), pytest.raises(APIException) as error:
        create(ctx, new_branch(org, "Dos"), integration, mode, store_ref="STORE-1")
    assert refused(error) == (409, "conflict", None)
    assert "STORE-1" not in str(error.value.detail)
    assert (calls(), link_count()) == ([], 1)


def test_RN_INT_23_same_store_ref_in_another_integration_is_accepted(org: Organization) -> None:
    """The reference is unique per integration, not per organization (Q-432 a))."""
    branch, ctx = new_branch(org), admin_of(org)
    for name in (NAME, "Cuenta 2"):
        with provider_for("manual"):
            create(ctx, branch, new_integration(org, name), "manual", store_ref="STORE-1")
    assert link_count() == 2


def test_RN_INT_23_store_created_but_already_linked_conflict_is_logged(org: Organization) -> None:
    """The constraint decides, after the call: the Store stays at the provider (§4.6, §11.1)."""
    first, second = new_branch(org, "Uno"), new_branch(org, "Dos")
    integration, ctx = new_integration(org, NAME), admin_of(org)
    taken = provider_store(key=store_key(integration.pk, second.pk))
    insert(first, integration, store_ref=taken.value, store_origin="manual")
    with capture_logs() as logs, pytest.raises(APIException) as error:
        create(ctx, second, integration, "create")
    assert refused(error) == (409, "conflict", None)
    assert (calls(), link_count()) == ([Operation.ENSURE_STORE], 1)
    [entry] = [each for each in logs if each["event"] == service.NOT_SAVED_EVENT]
    assert entry["integration_id"] == str(integration.pk)
    assert entry["branch_id"] == str(second.pk)
    assert (entry["provider_code"], entry["reason"]) == ("fake", "conflict")
    assert taken.value not in repr(entry)


# --- What the provider refuses ---


@pytest.mark.parametrize(
    ("raised", "answer"),
    [
        (ProviderUnavailable(provider_code="fake"), (503, "provider_unavailable", None)),
        (ProviderRateLimited(provider_code="fake"), (503, "provider_unavailable", None)),
        (
            ProviderUnknown(provider_code="fake", reason=ErrorReason.EXISTENCE_AMBIGUOUS),
            (503, "provider_unavailable", None),
        ),
        (
            ProviderUnavailable(provider_code="fake", reason=ErrorReason.CONNECTION_FAILED),
            (503, "provider_unavailable", None),
        ),
        (ProviderValidationError(provider_code="fake"), "provider_validation"),
        (
            ProviderValidationError(provider_code="fake", reason=ErrorReason.TOO_MANY_RESOURCES),
            "too_many_resources",
        ),
        (
            ProviderValidationError(provider_code="fake", reason=ErrorReason.POS_STORE_MISMATCH),
            "pos_store_mismatch",
        ),
        (ProviderRejected(provider_code="fake"), "provider_rejected"),
        (ProviderNotFound(provider_code="fake"), "provider_not_found"),
        (ProviderAuthError(provider_code="fake"), "auth_invalid"),
    ],
    ids=lambda value: str(value),
)
def test_RN_INT_23_provider_error_stores_nothing(
    org: Organization, recorded: RecordingSink, raised: IntegrationError, answer: Any
) -> None:
    expected = answer if isinstance(answer, tuple) else (409, "provider_rejected", answer)
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    world.script(Operation.ENSURE_STORE, raised)
    with pytest.raises(APIException) as error:
        create(ctx, branch, integration, "create")
    assert refused(error) == expected
    if expected[0] == 503:  # design.md §6.2: with Retry-After; the engine's reason is not shown
        assert getattr(error.value, "wait", 0) > 0
    assert link_count() == 0
    stored = Integration.objects.unscoped(PLATFORM).get(pk=integration.pk)
    is_auth = isinstance(raised, ProviderAuthError)  # provider_session marks it (RN-INT-21)
    assert (stored.connection_status == "credentials_invalid") is is_auth
    assert [str(event.action) for event in recorded.events] == (
        ["integration.connection_status_changed"] if is_auth else []
    )


def test_AC_INT_39_too_many_stores_to_import_rejected(org: Organization) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    ref = provider_store()
    provider_store("Otro", "segunda-clave")
    with registry_override(fake_adapter_class(list_limit=1)), pytest.raises(APIException) as error:
        create(ctx, branch, integration, "import", store_ref=ref.value)
    assert refused(error) == (409, "provider_rejected", "too_many_resources")
    assert link_count() == 0


def test_RN_INT_23_reasons_of_test_and_of_operation_are_separate_enums() -> None:
    of_test = {"auth_invalid", "provider_validation", "provider_rejected", "provider_not_found"}
    assert {reason.value for reason in ConnectionTestFailedReason} == of_test
    assert {reason.value for reason in ProviderRejectedReason} == {
        *of_test,
        "too_many_resources",
        "pos_store_mismatch",
    }


# --- Race ---


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
def test_AC_INT_43_two_concurrent_creations_leave_one_link(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    org, branch, integration = two_parts()
    first = Creation(admin_of(org), branch, integration)
    second = Creation(admin_of(org), branch, integration)
    inserted, release = threading.Event(), threading.Event()
    real: Callable[..., Any] = service.record_event

    def held(*args: Any, **kwargs: Any) -> Any:
        event = real(*args, **kwargs)
        if threading.current_thread() is first:
            inserted.set()
            assert release.wait(PATIENCE)
        return event

    monkeypatch.setattr(service, "record_event", held)
    first.start()
    try:
        assert inserted.wait(PATIENCE)
        second.start()  # its read does not see the first link: it asks for the same Store
        assert wait_for_a_blocked_backend()
    finally:
        release.set()
        first.join(PATIENCE)
        second.join(PATIENCE)

    assert first.error is None
    assert conflict_of(second) == (409, "conflict", None)
    assert link_count() == 1
    assert [str(event.action) for event in recorded.events] == ["branch_link.created"]
    assert [record.created for record in world.operations] == [True, False]  # one Store
