"""A name or a POS already used, retries and which refusal goes first (T-INT-39; RN-INT-12).

An active register's name once per link, without case, and the provider's reference once per
integration, in any state. What is known before the call is refused without calling the provider;
the constraints decide the rest, under a race included (Q-413 a), design.md §4.6). The POS is asked
for with a stable key, so a retry gets the same one.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import structlog
from rest_framework.exceptions import APIException, NotFound, ValidationError
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.external_keys import pos_key
from apps.integrations.engine import ErrorReason, Operation, ProviderUnavailable, ProviderUnknown
from apps.integrations.models import BranchLink
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.world import ChargeOutcome, world
from apps.integrations.services import create_cash_register as service
from apps.integrations.services.cash_registers import deactivate, update_cash_register
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.services.test_create_branch_link import calls, provider_for, refused
from tests.integrations.services.test_create_cash_register import (
    CAJA,
    MODES,
    create,
    link_to_store,
    provider_pos,
    ref_of,
)
from tests.integrations.services.test_create_cash_register_activity import (
    CHANGES,
    Change,
    Creation,
    Refusal,
    conflict_of,
)
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_replace_concurrency import (
    PATIENCE,
    wait_for_a_blocked_backend,
)
from tests.integrations.test_cash_register_constraints import INACTIVE, insert, register_count
from tests.tenancy.locking import new_org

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


@pytest.mark.parametrize("mode", ["create", "guessed"])
@pytest.mark.parametrize(("change", "_expected"), [(None, None), *CHANGES])
@pytest.mark.parametrize("foreign", ["branch", "integration"])
def test_AC_INT_19_other_org_is_not_found_before_its_body_or_activity(
    org: Organization, foreign: str, change: Change | None, _expected: Refusal | None, mode: str
) -> None:
    """``404`` whatever else is wrong: another answer would tell that it exists, and how it is."""
    own, other = link_to_store(org), link_to_store(new_org("B"))
    for link in (own, other):
        if change is not None:
            change(link)
    ids = {
        "branch_id": (other if foreign == "branch" else own).branch_id,
        "integration_id": (other if foreign == "integration" else own).integration_id,
    }
    with pytest.raises(NotFound):
        create(admin_of(org), BranchLink(**ids), mode, "")
    assert (calls(), register_count()) == ([], 0)


@pytest.mark.parametrize(("change", "_expected"), CHANGES)
def test_RN_INT_12_invalid_body_is_answered_before_the_activity(
    org: Organization, change: Change, _expected: Refusal
) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    change(link)
    for mode, name, codes in (
        ("guessed", CAJA, {"mode": ["invalid"]}),
        ("create", "", {"name": ["blank"]}),
    ):
        with pytest.raises(ValidationError) as error:
            create(ctx, link, mode, name)
        assert error.value.get_codes() == codes
    assert (calls(), register_count()) == ([], 0)


@pytest.mark.parametrize("mode", MODES)
def test_RN_INT_12_active_name_taken_conflict_without_calls(
    org: Organization, recorded: RecordingSink, mode: str
) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    insert(link, CAJA)
    with provider_for(mode), pytest.raises(APIException) as error:
        create(ctx, link, mode, " CAJA 1 ", **ref_of(mode))
    assert refused(error) == (409, "conflict", None)
    assert (calls(), register_count(), recorded.events) == ([], 1, [])


def test_RN_INT_12_name_is_free_on_another_link_and_after_an_inactive_register(
    org: Organization,
) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    insert(link, CAJA, **INACTIVE)
    create(ctx, link, "create")
    create(ctx, link_to_store(org, "Sur", beside=link), "create")
    assert register_count() == 3


@pytest.mark.parametrize("mode", ["import", "manual"])
@pytest.mark.parametrize("state", [{}, INACTIVE], ids=["active", "inactive"])
def test_RN_INT_12_provider_ref_taken_conflict_without_calls(
    org: Organization, mode: str, state: dict[str, Any]
) -> None:
    """Also by a register of another branch: the reference is unique per integration."""
    link, ctx = link_to_store(org), admin_of(org)
    insert(link_to_store(org, "Sur", beside=link), CAJA, provider_ref="POS-1", **state)
    with provider_for(mode), pytest.raises(APIException) as error:
        create(ctx, link, mode, provider_ref="POS-1")
    assert refused(error) == (409, "conflict", None)
    assert "POS-1" not in str(error.value.detail)
    assert (calls(), register_count()) == ([], 1)


@pytest.mark.parametrize("change", ["rename", "deactivate"])
def test_RN_INT_12_freed_name_reuses_the_pos_and_conflicts(org: Organization, change: str) -> None:
    """The POS stays with the register that was born with that name (design.md §4.6, #176)."""
    link, ctx = link_to_store(org), admin_of(org)
    first = create(ctx, link, "create")
    with tenant_scope(ctx):
        if change == "rename":
            update_cash_register(ctx, first.pk, {"name": "Caja vieja"})
        else:
            deactivate(ctx, first.pk)
    with capture_logs() as logs, pytest.raises(APIException) as error:
        create(ctx, link, "create")
    assert refused(error) == (409, "conflict", None)
    assert "punto de venta" in str(error.value.detail)  # what the screen explains
    assert [record.created for record in world.operations] == [True, False]
    assert register_count() == 1
    [entry] = [each for each in logs if each["event"] == service.NOT_SAVED_EVENT]
    assert entry["integration_id"] == str(link.integration_id)
    assert entry["branch_id"] == str(link.branch_id)
    assert (entry["provider_code"], entry["reason"]) == ("fake", "conflict")
    for value in (first.provider_ref, link.store_ref, CAJA):
        assert value not in repr(entry) + str(error.value.detail)


def test_RN_INT_12_pos_of_another_store_is_store_mismatch(org: Organization) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    key = pos_key(link.integration_id, link.branch_id, CAJA)
    provider_pos(link_to_store(org, "Sur", beside=link), key=key)
    with pytest.raises(APIException) as error:
        create(ctx, link, "create")
    assert refused(error) == (409, "provider_rejected", "pos_store_mismatch")
    assert register_count() == 0


@pytest.mark.parametrize(
    "lost",
    [
        ProviderUnavailable(provider_code="fake", reason=ErrorReason.TIMEOUT),
        ProviderUnknown(provider_code="fake", reason=ErrorReason.EXISTENCE_AMBIGUOUS),
    ],
    ids=["timeout", "ambiguous"],
)
def test_RN_INT_12_retry_after_a_lost_answer_reuses_the_pos(
    org: Organization, lost: Exception
) -> None:
    """The POS was made and its answer lost: the same request again duplicates nothing."""
    link, ctx = link_to_store(org), admin_of(org)
    world.script(Operation.ENSURE_POS, ChargeOutcome(lost=lost))
    with pytest.raises(APIException) as error:
        create(ctx, link, "create")
    assert refused(error) == (503, "provider_unavailable", None)
    assert register_count() == 0
    register = create(ctx, link, "create", " CAJA 1")  # the key does not see the case
    first, second = world.operations
    assert (first.created, second.created) == (True, False)
    assert second.provider_ref is not None
    assert first.provider_ref == second.provider_ref
    assert register.provider_ref == second.provider_ref.value


# --- Race ---


@pytest.mark.integration
@pytest.mark.django_db(transaction=True)
def test_RN_INT_12_two_concurrent_creations_leave_one_register(
    monkeypatch: pytest.MonkeyPatch, recorded: RecordingSink
) -> None:
    org = new_org("A")
    link = link_to_store(org)
    first, second = Creation(admin_of(org), link), Creation(admin_of(org), link)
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
        second.start()  # its read does not see the first register: it asks for the same POS
        assert wait_for_a_blocked_backend()
    finally:
        release.set()
        first.join(PATIENCE)
        second.join(PATIENCE)

    assert first.error is None
    assert conflict_of(second) == (409, "conflict", None)
    assert register_count() == 1
    assert [str(event.action) for event in recorded.events] == ["cash_register.created"]
    assert [record.created for record in world.operations] == [True, False]  # one POS
