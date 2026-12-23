"""The audit catalog of SPEC-04 and how its services emit it (RNF-INT-03, RN-INT-17, §6.4).

AC-INT-23 here is the base: the catalog against RNF-INT-03 with the names of design.md §6.4, and
what every event carries (actor, action, organization, the affected integration, register or link,
and the date in UTC). That each action is emitted by its service comes with the services, and the
completeness of ``AUDIT_TRIGGERS`` with T-INT-42. The expected names are copied from the spec on
purpose: changing the catalog takes changing this list too.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest

from apps.common.audit.port import AuditActor, AuditActorKind, get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.authz.roles import Role
from apps.common.tenancy.context import (
    OrgStatus,
    SystemActor,
    SystemReason,
    TenantContext,
    UserActor,
)
from apps.integrations.domain.audit_events import (
    ENTITY_KEYS,
    ORGANIZATION_EVENTS,
    IntegrationsAuditAction,
)
from apps.integrations.services.audit import AUDIT_TRIGGERS, audit_trigger, record_event

ORG_ID = uuid.uuid4()
USER_ID = uuid.uuid4()
INTEGRATION_ID = uuid.uuid4()
# RNF-INT-03 of spec.sdd.md 1.0.0, with the names design.md §6.4 fixes.
RNF_INT_03 = {
    "integration.created",
    "integration.updated",
    "integration.credentials_replaced",
    "integration.deactivated",
    "integration.reactivated",
    "integration.disconnected",
    "integration.connection_status_changed",
    "cash_register.created",
    "cash_register.updated",
    "cash_register.deactivated",
    "cash_register.reactivated",
    "branch_link.created",
    "branch_link.deactivated",
    "branch_link.reactivated",
    "integration.webhook_key_regenerated",
    "integration.credentials_reencrypted",
    "integration.field_data_migrated",  # 1.0.10 (RF-INT-16)
    "transition.rejected",
}


def user_ctx() -> TenantContext:
    actor = UserActor(user_id=USER_ID, membership_id=uuid.uuid4(), role=Role.ADMIN)
    return TenantContext(ORG_ID, OrgStatus.ACTIVE, actor)


@pytest.fixture
def recorded() -> Iterator[RecordingSink]:
    sink = get_sink()
    assert isinstance(sink, RecordingSink)
    sink.clear()
    yield sink
    sink.clear()


def test_AC_INT_23_catalog_matches_rnf_int_03() -> None:
    assert {action.value for action in IntegrationsAuditAction} == RNF_INT_03
    assert {
        IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REENCRYPTED,
        IntegrationsAuditAction.INTEGRATION_FIELD_DATA_MIGRATED,
    } == ORGANIZATION_EVENTS
    assert {"integration_id", "cash_register_id", "branch_link_id"} == ENTITY_KEYS


@pytest.mark.parametrize(
    "action", sorted(set(IntegrationsAuditAction) - ORGANIZATION_EVENTS), ids=str
)
def test_AC_INT_23_event_carries_actor_action_organization_entity_and_date(
    action: IntegrationsAuditAction, recorded: RecordingSink
) -> None:
    event = record_event(action, ctx=user_ctx(), metadata={"integration_id": str(INTEGRATION_ID)})

    assert recorded.events == [event]
    assert event.action == action.value
    assert event.actor == AuditActor(kind=AuditActorKind.USER, id=USER_ID)
    assert event.organization_id == ORG_ID
    assert event.metadata == {"integration_id": str(INTEGRATION_ID)}
    assert event.occurred_at.utcoffset() == timedelta(0)


@pytest.mark.parametrize("entity", sorted(ENTITY_KEYS))
def test_RN_INT_17_any_affected_entity_names_the_event(
    entity: str, recorded: RecordingSink
) -> None:
    event = record_event(
        IntegrationsAuditAction.TRANSITION_REJECTED,
        ctx=user_ctx(),
        metadata={entity: str(uuid.uuid4()), "status": "active", "event": "reactivate"},
    )

    assert recorded.events == [event]


@pytest.mark.parametrize(
    "metadata", [None, {}, {"organization_id": str(ORG_ID)}, {"changed_fields": ["name"]}]
)
def test_RN_INT_17_an_event_without_its_entity_is_refused(
    metadata: dict[str, object] | None, recorded: RecordingSink
) -> None:
    with pytest.raises(ValueError, match="must name its"):
        record_event(IntegrationsAuditAction.INTEGRATION_UPDATED, ctx=user_ctx(), metadata=metadata)

    assert recorded.events == []


def test_RN_INT_17_reencryption_is_per_organization_by_the_operator(
    recorded: RecordingSink,
) -> None:
    ctx = TenantContext(ORG_ID, OrgStatus.ACTIVE, SystemActor(SystemReason.PLATFORM_COMMAND))
    operator = AuditActor.platform_operator("ops@hub.test")

    event = record_event(
        IntegrationsAuditAction.INTEGRATION_CREDENTIALS_REENCRYPTED,
        ctx=ctx,
        actor=operator,
        metadata={"count": 2, "from_key_ids": ["k1"], "to_key_id": "k2"},
    )

    assert event.actor.kind is AuditActorKind.PLATFORM_OPERATOR
    assert event.organization_id == ORG_ID
    assert recorded.events == [event]


def test_RN_INT_17_record_event_refuses_an_unknown_action(recorded: RecordingSink) -> None:
    with pytest.raises(ValueError, match="is not a valid IntegrationsAuditAction"):
        record_event("branch.created", ctx=user_ctx(), metadata={"integration_id": "x"})  # type: ignore[arg-type]

    assert recorded.events == []


def test_RN_INT_17_audit_trigger_registers_one_function_per_action() -> None:
    registry: dict[IntegrationsAuditAction, object] = {}

    @audit_trigger(IntegrationsAuditAction.INTEGRATION_CREATED, registry=registry)  # type: ignore[arg-type]
    def create() -> None: ...

    assert registry == {IntegrationsAuditAction.INTEGRATION_CREATED: create}
    with pytest.raises(ValueError, match="already has a trigger"):

        @audit_trigger(IntegrationsAuditAction.INTEGRATION_CREATED, registry=registry)  # type: ignore[arg-type]
        def other() -> None: ...

    # The services register their own entries when they arrive (T-INT-42 checks them all).
    assert set(AUDIT_TRIGGERS) <= set(IntegrationsAuditAction)
