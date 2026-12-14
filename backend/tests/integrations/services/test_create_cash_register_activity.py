"""Activity and races of a new cash register (T-INT-39; AC-INT-19, AC-INT-40, AC-INT-46).

A register is only created on an active integration, an active ``Branch`` and their active link
(RN-INT-12, Q-424, Q-431 b)): checked before the call to the provider (nothing is called) and again
under the locks, so a deactivation between the call and the ``INSERT`` saves nothing (design.md
§4.6). The races use threads, each with its own connection (``transaction=True``), and force the
order instead of hoping for it.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from typing import Any, ClassVar

import pytest
import structlog
from django.db import connection, transaction
from django.db.transaction import TransactionManagementError
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.exceptions import APIException
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import OrgStatus, TenantContext
from apps.common.tenancy.current import tenant_scope
from apps.common.tenancy.errors import OrganizationSuspended
from apps.integrations.engine import EnsurePos, Operation, ProviderRef
from apps.integrations.models import BranchLink, CashRegister, CredentialSet, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import world
from apps.integrations.services import create_cash_register as service
from apps.integrations.services.branch_links import deactivate_link, reactivate_link
from apps.tenancy.models import Branch
from tests.fakes.engine import registry_override
from tests.integrations.services.test_create_branch_link import calls, provider_for, refused
from tests.integrations.services.test_create_cash_register import (
    MODES,
    create,
    link_to_store,
    ref_of,
)
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_replace_concurrency import (
    PATIENCE,
    wait_for_a_blocked_backend,
)
from tests.integrations.services.test_resolve_context import new_integration
from tests.integrations.test_cash_register_constraints import register_count
from tests.tenancy.locking import PLATFORM, new_org, set_status

pytestmark = pytest.mark.django_db

NOT_SAVED = "integrations.cash_register_not_saved"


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


def deactivate_integration(link: BranchLink) -> None:
    Integration.objects.unscoped(PLATFORM).filter(pk=link.integration_id).update(
        status="inactive", deactivated_at=timezone.now()
    )


def disconnect_integration(link: BranchLink) -> None:
    now = timezone.now()
    CredentialSet.objects.unscoped(PLATFORM).filter(integration_id=link.integration_id).delete()
    Integration.objects.unscoped(PLATFORM).filter(pk=link.integration_id).update(
        status="disconnected", deactivated_at=now, disconnected_at=now
    )


def deactivate_branch(link: BranchLink) -> None:
    Branch.objects.unscoped(PLATFORM).filter(pk=link.branch_id).update(
        is_active=False, deactivated_at=timezone.now()
    )


def deactivate_the_link(link: BranchLink) -> None:
    BranchLink.objects.unscoped(PLATFORM).filter(pk=link.pk).update(
        is_active=False, deactivated_at=timezone.now()
    )


Change = Callable[[BranchLink], None]
Refusal = tuple[int, str, str]
INTEGRATION_INACTIVE: Refusal = (409, "resource_inactive", "integration_inactive")
BRANCH_INACTIVE: Refusal = (409, "resource_inactive", "branch_inactive")
LINK_INACTIVE: Refusal = (409, "branch_link_required", "inactive")
CHANGES: list[tuple[Change, Refusal]] = [
    (deactivate_integration, INTEGRATION_INACTIVE),
    (disconnect_integration, INTEGRATION_INACTIVE),
    (deactivate_branch, BRANCH_INACTIVE),
    (deactivate_the_link, LINK_INACTIVE),
]


class During(FakeAdapter):
    """Runs ``change`` while the provider answers: between the first check and the ``INSERT``."""

    change: ClassVar[Callable[[], None]]

    def _ensure_pos(self, request: EnsurePos) -> ProviderRef:
        ref = super()._ensure_pos(request)
        type(self).change()
        return ref


# --- Before the call ---


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(("change", "expected"), CHANGES[:3])
def test_AC_INT_46_cash_register_on_inactive_integration_or_branch_rejected(
    recorded: RecordingSink, change: Change, expected: Refusal, mode: str
) -> None:
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    change(link)
    with (
        provider_for(mode),
        capture_logs() as logs,
        pytest.raises(APIException) as error,
    ):
        create(ctx, link, mode, **ref_of(mode))
    assert refused(error) == expected
    assert (calls(), register_count(), recorded.events) == ([], 0, [])
    assert NOT_SAVED not in [each["event"] for each in logs]


@pytest.mark.parametrize("mode", MODES)
def test_AC_INT_19_without_or_inactive_link_rejected(recorded: RecordingSink, mode: str) -> None:
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    # The branch is linked, but to another integration of the organization.
    unlinked = BranchLink(
        branch_id=link.branch_id, integration_id=new_integration(org, "Cuenta 2").pk
    )
    with provider_for(mode), pytest.raises(APIException) as error:
        create(ctx, unlinked, mode, **ref_of(mode))
    assert refused(error) == (409, "branch_link_required", "missing")

    deactivate_the_link(link)
    with provider_for(mode), pytest.raises(APIException) as error:
        create(ctx, link, mode, **ref_of(mode))
    assert refused(error) == LINK_INACTIVE
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


def test_AC_INT_46_resource_inactive_is_answered_before_the_link() -> None:
    """Integration, then ``Branch``, then link: each one inactive on top of the next."""
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    for change, expected in (
        (deactivate_the_link, LINK_INACTIVE),
        (deactivate_branch, BRANCH_INACTIVE),
        (deactivate_integration, INTEGRATION_INACTIVE),
    ):
        change(link)
        with pytest.raises(APIException) as error:
            create(ctx, link, "create")
        assert refused(error) == expected
    unlinked = BranchLink(
        branch_id=link.branch_id, integration_id=new_integration(org, "Cuenta 2").pk
    )
    with pytest.raises(APIException) as error:  # no link, and the branch still inactive
        create(ctx, unlinked, "create")
    assert refused(error) == BRANCH_INACTIVE
    assert (calls(), register_count()) == ([], 0)


def test_AC_INT_40_no_new_cash_register_on_inactive_link() -> None:
    """The real deactivation: the register that was there stays active, and no new one is born."""
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    before = create(ctx, link, "create")
    with tenant_scope(ctx):
        deactivate_link(ctx, link.pk)
    world.operations.clear()
    for mode in MODES:
        with provider_for(mode), pytest.raises(APIException) as error:
            create(ctx, link, mode, "Caja 2", **ref_of(mode))
        assert refused(error) == LINK_INACTIVE
    stored = CashRegister.objects.unscoped(PLATFORM).get()
    assert (stored.pk, stored.is_active, calls()) == (before.pk, True, [])
    with tenant_scope(ctx):
        reactivate_link(ctx, link.pk)
    create(ctx, link, "create", "Caja 2")
    assert register_count() == 2


def test_RN_INT_15_suspended_organization_rejected_without_calls() -> None:
    org = new_org("A", OrgStatus.SUSPENDED)
    link = link_to_store(org)
    with pytest.raises(OrganizationSuspended):
        create(admin_of(org, OrgStatus.SUSPENDED), link, "create")
    assert (calls(), register_count()) == ([], 0)


# --- Between the call and the insert ---


@pytest.mark.parametrize(("change", "expected"), CHANGES)
def test_AC_INT_46_deactivation_between_call_and_insert_rejected(
    recorded: RecordingSink, change: Change, expected: Refusal
) -> None:
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    During.change = staticmethod(lambda: change(link))
    with (
        registry_override(During),
        capture_logs() as logs,
        pytest.raises(APIException) as error,
    ):
        create(ctx, link, "create")
    assert refused(error) == expected
    assert (calls(), register_count(), recorded.events) == ([Operation.ENSURE_POS], 0, [])
    [entry] = [each for each in logs if each["event"] == NOT_SAVED]
    assert entry["reason"] == expected[1]


def test_RN_INT_12_retry_after_reactivating_the_link_reuses_the_pos() -> None:
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    During.change = staticmethod(lambda: deactivate_the_link(link))
    with registry_override(During), pytest.raises(APIException):
        create(ctx, link, "create")
    with tenant_scope(ctx):
        reactivate_link(ctx, link.pk)
    register = create(ctx, link, "create")
    first, second = world.operations
    assert (first.created, second.created) == (True, False)  # the stable key (design.md §4.6)
    assert first.provider_ref == second.provider_ref == ProviderRef(register.provider_ref)


def test_RN_INT_15_suspension_between_call_and_insert_rejected(recorded: RecordingSink) -> None:
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    During.change = staticmethod(lambda: set_status(org, OrgStatus.SUSPENDED))
    with registry_override(During), pytest.raises(OrganizationSuspended):
        create(ctx, link, "create")
    assert (register_count(), recorded.events) == (0, [])


def test_RN_INT_12_disconnected_before_the_session_is_inactive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After the first check and before the set is read: no credentials, so no call."""
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    real: Callable[..., Any] = service.provider_session

    def late(*args: Any, **kwargs: Any) -> Any:
        disconnect_integration(link)
        return real(*args, **kwargs)

    monkeypatch.setattr(service, "provider_session", late)
    with pytest.raises(APIException) as error:
        create(ctx, link, "create")
    assert refused(error) == INTEGRATION_INACTIVE
    assert (calls(), register_count()) == ([], 0)


def test_AC_INT_46_locks_in_the_fixed_order() -> None:
    """Organization → integration → ``Branch`` → link (design.md §4.6), then the ``INSERT``."""
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    with provider_for("manual"), CaptureQueriesContext(connection) as queries:
        create(ctx, link, "manual", provider_ref="POS-1")
    statements = [each["sql"] for each in queries.captured_queries]
    locks = [sql for sql in statements if sql.endswith((" FOR KEY SHARE", " FOR NO KEY UPDATE"))]
    tables = [
        "tenancy_organization",
        "integrations_integration",
        "tenancy_branch",
        "integrations_branchlink",
    ]
    assert [next(table for table in tables if f'FROM "{table}"' in sql) for sql in locks] == tables
    inserted = 'INSERT INTO "integrations_cashregister"'
    [insert] = [sql for sql in statements if sql.startswith(inserted)]
    assert statements.index(insert) > statements.index(locks[-1])


def test_RN_INT_12_create_never_inside_a_transaction() -> None:
    org = new_org("A")
    link, ctx = link_to_store(org), admin_of(org)
    with transaction.atomic(), pytest.raises(TransactionManagementError):
        create(ctx, link, "create")
    assert (calls(), register_count()) == ([], 0)


# --- Races ---


class Creation(threading.Thread):
    """One ``create_cash_register`` in its own thread, connection and transaction."""

    def __init__(self, ctx: TenantContext, link: BranchLink) -> None:
        super().__init__(daemon=True)
        self.ctx, self.link = ctx, link
        self.error: BaseException | None = None

    def run(self) -> None:
        try:
            create(self.ctx, self.link, "create")
        except BaseException as error:  # handed to the test, which asserts on it
            self.error = error
        finally:
            connection.close()


def conflict_of(thread: Creation) -> tuple[int, object, object]:
    assert isinstance(thread.error, APIException)
    reason = getattr(thread.error, "problem_reason", None)
    return thread.error.status_code, thread.error.get_codes(), reason


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("change", "expected"),
    [CHANGES[0], CHANGES[2], CHANGES[3]],
    ids=["integration", "branch", "link"],
)
def test_AC_INT_46_concurrent_deactivation_is_seen_under_the_lock(
    recorded: RecordingSink, change: Change, expected: Refusal
) -> None:
    org = new_org("A")
    link = link_to_store(org)
    creation = Creation(admin_of(org), link)
    written, release = threading.Event(), threading.Event()

    def deactivation() -> None:
        try:
            with transaction.atomic():
                change(link)
                written.set()
                assert release.wait(PATIENCE)
        finally:
            connection.close()

    other = threading.Thread(target=deactivation, daemon=True)
    other.start()
    try:
        assert written.wait(PATIENCE)  # locked, not committed: the first check passes
        creation.start()
        assert wait_for_a_blocked_backend()
    finally:
        release.set()
        other.join(PATIENCE)
        creation.join(PATIENCE)
    assert conflict_of(creation) == expected
    assert (calls(), register_count(), recorded.events) == ([Operation.ENSURE_POS], 0, [])
