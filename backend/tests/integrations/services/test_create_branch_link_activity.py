"""Activity and races of a new ``Branch`` ↔ integration link (T-INT-37; AC-INT-46, Q-431 b)).

A link is only created on an active integration and an active ``Branch``: checked before the call
to the provider (nothing is called) and again under the locks, so a deactivation between the call
and the ``INSERT`` saves nothing (design.md §4.6). The races use threads, each with its own
connection (``transaction=True``), and force the order instead of hoping for it.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Iterator
from typing import Any, ClassVar

import pytest
import structlog
from django.db import connection, transaction
from django.db.transaction import TransactionManagementError
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.engine import EnsureStore, Operation, ProviderRef
from apps.integrations.models import BranchLink, CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.services import create_branch_link as service
from apps.tenancy.models import Branch, Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_create_branch_link import (
    NAME,
    calls,
    create,
    provider_for,
    refused,
)
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_replace_concurrency import (
    PATIENCE,
    wait_for_a_blocked_backend,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.integrations.test_branch_link_constraints import link_count, new_branch
from tests.tenancy.locking import PLATFORM, new_org, set_status

pytestmark = pytest.mark.django_db

MODES = ["create", "import", "manual", "none"]
NOT_SAVED = "integrations.branch_link_not_saved"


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


def deactivate_integration(integration: Integration, _: Branch) -> None:
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        status="inactive", deactivated_at=timezone.now()
    )


def disconnect_integration(integration: Integration, _: Branch) -> None:
    now = timezone.now()
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=integration.pk).delete()
    Integration.objects.unscoped(PLATFORM).filter(pk=integration.pk).update(
        status="disconnected", deactivated_at=now, disconnected_at=now
    )


def deactivate_branch(_: Integration, branch: Branch) -> None:
    Branch.objects.unscoped(PLATFORM).filter(pk=branch.pk).update(
        is_active=False, deactivated_at=timezone.now()
    )


Change = Callable[[Integration, Branch], None]
CHANGES: list[tuple[Change, str]] = [
    (deactivate_integration, "integration_inactive"),
    (disconnect_integration, "integration_inactive"),
    (deactivate_branch, "branch_inactive"),
]


def ref_of(mode: str) -> dict[str, str]:
    return {"store_ref": "STORE-1"} if mode in ("import", "manual") else {}


class During(FakeAdapter):
    """Runs ``change`` while the provider answers: between the first check and the ``INSERT``."""

    change: ClassVar[Callable[[], None]]

    def _ensure_store(self, request: EnsureStore) -> ProviderRef:
        ref = super()._ensure_store(request)
        type(self).change()
        return ref


# --- AC-INT-46: before the call ---


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(("change", "reason"), CHANGES)
def test_AC_INT_46_inactive_integration_or_branch_rejected_without_calls(
    recorded: RecordingSink, change: Change, reason: str, mode: str
) -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    change(integration, branch)
    with (
        provider_for(mode),
        capture_logs() as logs,
        pytest.raises(APIException) as error,
    ):
        create(ctx, branch, integration, mode, **ref_of(mode))
    assert refused(error) == (409, "resource_inactive", reason)
    assert (calls(), link_count(), recorded.events) == ([], 0, [])
    assert NOT_SAVED not in [each["event"] for each in logs]


def test_AC_INT_46_both_inactive_names_the_integration() -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    deactivate_integration(integration, branch)
    deactivate_branch(integration, branch)
    with pytest.raises(APIException) as error:
        create(ctx, branch, integration, "create")
    assert refused(error) == (409, "resource_inactive", "integration_inactive")


@pytest.mark.parametrize("mode", ["create", "guessed"])
@pytest.mark.parametrize("change", [None, deactivate_integration, deactivate_branch])
@pytest.mark.parametrize("foreign", ["branch", "integration"])
def test_RN_INT_13_other_org_is_not_found_before_its_body_or_activity(
    foreign: str, change: Change | None, mode: str
) -> None:
    """``404`` whatever else is wrong: another answer would tell that it exists, and how it is."""
    org, other = new_org("A"), new_org("B")
    branch = new_branch(other if foreign == "branch" else org)
    integration = new_integration(other if foreign == "integration" else org, NAME)
    if change is not None:
        change(integration, branch)
    with pytest.raises(NotFound):
        create(admin_of(org), branch, integration, mode, data={"floor": "2"})
    assert (calls(), link_count()) == ([], 0)


@pytest.mark.parametrize(("change", "_reason"), CHANGES)
def test_RN_INT_23_invalid_body_is_answered_before_the_activity(
    change: Change, _reason: str
) -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    change(integration, branch)
    with pytest.raises(ValidationError) as error:
        create(ctx, branch, integration, "guessed")
    assert error.value.get_codes() == {"store_mode": ["invalid"]}
    with pytest.raises(ValidationError) as error:
        create(ctx, branch, integration, "create", data={})
    assert error.value.get_codes() == {"data.location": ["required"]}
    assert (calls(), link_count()) == ([], 0)


def test_RN_INT_15_suspended_organization_rejected_without_calls() -> None:
    org = new_org("A", OrgStatus.SUSPENDED)
    branch, integration = new_branch(org), new_integration(org, NAME)
    with pytest.raises(OrganizationSuspended):
        create(admin_of(org, OrgStatus.SUSPENDED), branch, integration, "create")
    assert (calls(), link_count()) == ([], 0)


# --- AC-INT-46: between the call and the insert ---


@pytest.mark.parametrize(("change", "reason"), CHANGES)
def test_AC_INT_46_deactivation_between_call_and_insert_rejected(
    recorded: RecordingSink, change: Change, reason: str
) -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    During.change = staticmethod(lambda: change(integration, branch))
    with (
        registry_override(During),
        capture_logs() as logs,
        pytest.raises(APIException) as error,
    ):
        create(ctx, branch, integration, "create")
    assert refused(error) == (409, "resource_inactive", reason)
    assert (calls(), link_count(), recorded.events) == ([Operation.ENSURE_STORE], 0, [])
    [entry] = [each for each in logs if each["event"] == NOT_SAVED]
    assert entry["reason"] == "resource_inactive"


def test_AC_INT_46_retry_after_reactivating_reuses_the_store() -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    During.change = staticmethod(lambda: deactivate_branch(integration, branch))
    with registry_override(During), pytest.raises(APIException):
        create(ctx, branch, integration, "create")
    Branch.objects.unscoped(PLATFORM).filter(pk=branch.pk).update(
        is_active=True, deactivated_at=None
    )
    link = create(ctx, branch, integration, "create")
    first, second = world.operations
    assert (first.created, second.created) == (True, False)  # the stable key (design.md §4.6)
    assert first.provider_ref == second.provider_ref == ProviderRef(link.store_ref)


def test_RN_INT_15_suspension_between_call_and_insert_rejected(recorded: RecordingSink) -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    During.change = staticmethod(lambda: set_status(org, OrgStatus.SUSPENDED))
    with registry_override(During), pytest.raises(OrganizationSuspended):
        create(ctx, branch, integration, "create")
    assert (link_count(), recorded.events) == (0, [])


def test_RN_INT_23_disconnected_before_the_session_is_inactive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After the first check and before the set is read: no credentials, so no call."""
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    real: Callable[..., Any] = service.provider_session

    def late(*args: Any, **kwargs: Any) -> Any:
        disconnect_integration(integration, branch)
        return real(*args, **kwargs)

    monkeypatch.setattr(service, "provider_session", late)
    with pytest.raises(APIException) as error:
        create(ctx, branch, integration, "create")
    assert refused(error) == (409, "resource_inactive", "integration_inactive")
    assert (calls(), link_count()) == ([], 0)


def test_AC_INT_46_locks_in_the_fixed_order() -> None:
    """Organization → integration → ``Branch`` (design.md §4.6), then the ``INSERT``."""
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    with CaptureQueriesContext(connection) as queries:
        create(ctx, branch, integration, "create")
    statements = [each["sql"] for each in queries.captured_queries]
    locks = [sql for sql in statements if sql.endswith((" FOR KEY SHARE", " FOR NO KEY UPDATE"))]
    tables = ["tenancy_organization", "integrations_integration", "tenancy_branch"]
    assert [next(table for table in tables if f'FROM "{table}"' in sql) for sql in locks] == tables
    inserted = 'INSERT INTO "integrations_branchlink"'
    [insert] = [sql for sql in statements if sql.startswith(inserted)]
    assert statements.index(insert) > statements.index(locks[-1])


def test_RN_INT_23_create_never_inside_a_transaction() -> None:
    org = new_org("A")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    with transaction.atomic(), pytest.raises(TransactionManagementError):
        create(ctx, branch, integration, "create")
    assert (calls(), link_count()) == ([], 0)


# --- Races ---


class Creation(threading.Thread):
    """One ``create_branch_link`` in its own thread, connection and transaction."""

    def __init__(self, ctx: TenantContext, branch: Branch, integration: Integration) -> None:
        super().__init__(daemon=True)
        self.ctx, self.ids = ctx, (branch.pk, integration.pk)
        self.error: BaseException | None = None
        self.link: BranchLink | None = None

    def run(self) -> None:
        branch_id, integration_id = self.ids
        try:
            with tenant_scope(self.ctx):
                self.link = service.create_branch_link(
                    self.ctx,
                    branch_id=branch_id,
                    integration_id=integration_id,
                    store_mode="create",
                    data={"location": "Centro"},
                )
        except BaseException as error:  # handed to the test, which asserts on it
            self.error = error
        finally:
            connection.close()


def conflict_of(thread: Creation) -> tuple[int, object, object]:
    assert isinstance(thread.error, APIException)
    reason = getattr(thread.error, "problem_reason", None)
    return thread.error.status_code, thread.error.get_codes(), reason


def two_parts() -> tuple[Organization, Branch, Integration]:
    org = new_org(f"A-{uuid.uuid4().hex[:6]}")
    return org, new_branch(org), new_integration(org, NAME)


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("change", "reason"), [CHANGES[0], CHANGES[2]], ids=["integration", "branch"]
)
def test_AC_INT_46_concurrent_deactivation_is_seen_under_the_lock(
    recorded: RecordingSink, change: Change, reason: str
) -> None:
    org, branch, integration = two_parts()
    creation = Creation(admin_of(org), branch, integration)
    written, release = threading.Event(), threading.Event()

    def deactivation() -> None:
        try:
            with transaction.atomic():
                change(integration, branch)
                written.set()
                assert release.wait(PATIENCE)
        finally:
            connection.close()

    other = threading.Thread(target=deactivation, daemon=True)
    other.start()
    try:
        assert written.wait(PATIENCE)  # locked, not committed: the first check of the link passes
        creation.start()
        assert wait_for_a_blocked_backend()
    finally:
        release.set()
        other.join(PATIENCE)
        creation.join(PATIENCE)
    assert conflict_of(creation) == (409, "resource_inactive", reason)
    assert (calls(), link_count(), recorded.events) == ([Operation.ENSURE_STORE], 0, [])
