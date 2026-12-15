"""Create a ``Branch`` ↔ integration link (``services/create_branch_link.py``; T-INT-37).

On the real database, with the ``FakeAdapter`` (design.md §4.6): the data is checked against the
adapter's schema before any call (AC-INT-34); ``create`` stores what ``ensure_store`` gives and
``import`` a Store that ``list_stores`` has (AC-INT-39, Q-428); ``manual`` and ``none`` never
reach the provider and are only for an adapter without ``POS_MANAGEMENT`` (Q-438 a)). What the
provider refuses, and a pair or a Store already linked, are
``test_create_branch_link_conflicts.py``; what an inactive integration or branch does,
``test_create_branch_link_activity.py``. Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from decimal import Decimal
from typing import Any, ClassVar

import pytest
import structlog
from rest_framework.exceptions import APIException, NotFound, ValidationError
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import TenantContext, UserActor
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.external_keys import store_key
from apps.integrations.engine import (
    Capability,
    EnsureStore,
    FieldIssue,
    FieldSchema,
    FieldSection,
    FieldSpec,
    FieldType,
    Operation,
    ProviderEnvironment,
    ProviderRef,
    ProviderRegistry,
)
from apps.integrations.models import BranchLink, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.branch_links import list_links
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.create_branch_link import create_branch_link
from apps.tenancy.models import Branch, Organization
from tests.fakes.engine import registry_override
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import link_count, new_branch
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

NAME = "Cuenta 1"
PLACE = "Av. Siempreviva 742"
DATA = {"location": PLACE}
NO_POS = fake_adapter_class(
    capabilities=FakeAdapter.capabilities - {Capability.POS_MANAGEMENT},
    field_schema=FieldSchema(
        credentials=FakeAdapter.field_schema.credentials,
        configuration=FakeAdapter.field_schema.configuration,
        branch_link=(),
    ),
)


BY_HAND = ("manual", "none")


def provider_for(mode: str) -> AbstractContextManager[ProviderRegistry]:
    """The fake that admits ``mode``: by hand only without ``POS_MANAGEMENT`` (Q-438 a))."""
    return registry_override(NO_POS if mode in BY_HAND else FakeAdapter)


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


def create(
    ctx: TenantContext, branch: Branch, integration: Integration, mode: object, **fields: Any
) -> BranchLink:
    """As the route will run it: under the tenant the middleware sets."""
    fields.setdefault("data", {} if mode in BY_HAND else DATA)
    ids = {"branch_id": branch.pk, "integration_id": integration.pk}
    with tenant_scope(ctx):
        return create_branch_link(ctx, **ids, store_mode=mode, **fields)


def refused(error: pytest.ExceptionInfo[Any]) -> tuple[int, object, object]:
    """Status, code and closed ``reason`` of the error, as the API shows them."""
    raised = error.value
    assert isinstance(raised, APIException)
    return raised.status_code, raised.get_codes(), getattr(raised, "problem_reason", None)


def calls() -> list[Operation]:
    return [record.operation for record in world.operations]


def provider_store(name: str = "Local del proveedor", key: str = "otra-clave") -> ProviderRef:
    """A Store the account of ``NAME`` already has at the provider."""
    ref = fake(token=secrets_of(NAME)["api_token"]).ensure_store(EnsureStore(key, name, DATA))
    world.operations.clear()
    return ref


# --- AC-INT-34 ---


@pytest.mark.parametrize("mode", ["create", "none"])
def test_AC_INT_34_create_link_with_valid_data_and_event(
    org: Organization, recorded: RecordingSink, mode: str
) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    with provider_for(mode), capture_logs() as logs:
        link = create(ctx, branch, integration, mode)

    stored = BranchLink.objects.unscoped(PLATFORM).get()
    assert stored.pk == link.pk
    assert stored.organization_id == org.id
    assert (stored.branch_id, stored.integration_id) == (branch.pk, integration.pk)
    assert stored.data == (DATA if mode == "create" else {})
    assert (stored.is_active, stored.deactivated_at) == (True, None)
    assert isinstance(ctx.actor, UserActor)
    assert stored.created_by_id == ctx.actor.user_id
    with tenant_scope(ctx):
        assert [each.pk for each in list_links(ctx)] == [link.pk]

    [event] = recorded.events
    origin = {"create": "created", "none": "none"}[mode]
    assert (event.action, event.organization_id) == ("branch_link.created", org.id)
    assert event.metadata == {"branch_link_id": str(link.pk), "store_origin": origin}
    assert AUDIT_TRIGGERS[event.action] is create_branch_link  # type: ignore[index]
    for value in (*secrets_of(NAME).values(), PLACE):  # neither a secret nor the link's data
        assert value not in repr(logs) + repr(event)


@pytest.mark.parametrize("mode", ["create", "import"])
def test_AC_INT_34_missing_required_data_names_field(
    org: Organization, recorded: RecordingSink, mode: str
) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    ref = {"store_ref": "STORE-1"} if mode == "import" else {}
    for data, codes in (
        ({}, {"data.location": ["required"]}),
        (None, {"data.location": ["required"]}),
        ({"location": 7}, {"data.location": ["invalid"]}),
        ({**DATA, "floor": "2"}, {"data.floor": ["unknown_field"]}),
        ("texto", {"data": ["invalid"]}),
    ):
        with pytest.raises(ValidationError) as error:
            create(ctx, branch, integration, mode, data=data, **ref)
        assert error.value.get_codes() == codes
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


def test_AC_INT_34_field_issue_from_validate_fields_names_field_without_calls(
    org: Organization,
) -> None:
    class Picky(FakeAdapter):
        seen: ClassVar[list[object]] = []

        @classmethod
        def validate_fields(
            cls, section: FieldSection, values: Any, *, environment: ProviderEnvironment
        ) -> tuple[FieldIssue, ...]:
            cls.seen.append((section, dict(values), environment))
            return (FieldIssue(section, "location"),)

    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    with registry_override(Picky), pytest.raises(ValidationError) as error:
        create(ctx, branch, integration, "create")
    assert error.value.get_codes() == {"data.location": ["invalid"]}
    assert PLACE not in str(error.value.detail)
    assert Picky.seen == [(FieldSection.BRANCH_LINK, DATA, ProviderEnvironment.TEST)]
    assert (calls(), link_count()) == ([], 0)


def test_RN_INT_23_mode_and_reference_are_checked_without_calls(org: Organization) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    cases: list[tuple[object, object, dict[str, list[str]]]] = [
        (None, None, {"store_mode": ["required"]}),
        ("created", None, {"store_mode": ["invalid"]}),
        (3, None, {"store_mode": ["invalid"]}),
        ("manual", None, {"store_ref": ["required"]}),
        ("manual", "", {"store_ref": ["required"]}),
        ("import", None, {"store_ref": ["required"]}),
        ("manual", 7, {"store_ref": ["invalid"]}),
        ("manual", "con espacio", {"store_ref": ["invalid"]}),
        ("manual", "x" * 129, {"store_ref": ["invalid"]}),
        ("create", "STORE-1", {"store_ref": ["unknown_field"]}),
        ("none", "STORE-1", {"store_ref": ["unknown_field"]}),
    ]
    for mode, ref, codes in cases:
        with provider_for(str(mode)), pytest.raises(ValidationError) as error:
            create(ctx, branch, integration, mode, store_ref=ref)
        assert error.value.get_codes() == codes, (mode, ref)
    for mode, ref in (("manual", "STORE-1"), ("none", None)):  # the data is checked there too
        for data, codes in (
            (DATA, {"data.location": ["unknown_field"]}),
            ("x", {"data": ["invalid"]}),
        ):
            with provider_for(mode), pytest.raises(ValidationError) as error:
                create(ctx, branch, integration, mode, store_ref=ref, data=data)
            assert error.value.get_codes() == codes
    assert (calls(), link_count()) == ([], 0)


def test_RN_INT_13_branch_or_integration_of_other_org_not_found(org: Organization) -> None:
    other = new_org("B")
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    foreign_branch, foreign_integration = new_branch(other), new_integration(other, "Cuenta B")
    for each_branch, each_integration in (
        (foreign_branch, integration),
        (branch, foreign_integration),
    ):
        with pytest.raises(NotFound):
            create(ctx, each_branch, each_integration, "create")
    assert (calls(), link_count()) == ([], 0)


def test_RN_INT_23_link_is_created_by_a_user(org: Organization) -> None:
    ctx = system_ctx(org.id)
    with pytest.raises(TypeError):
        create(ctx, new_branch(org), new_integration(org, NAME), "none")
    assert link_count() == 0


# --- AC-INT-39 ---


class Seen(FakeAdapter):
    """Keeps what ``ensure_store`` was asked for; its schema has a decimal (C-02)."""

    requests: ClassVar[list[EnsureStore]] = []
    field_schema = FieldSchema(
        credentials=FakeAdapter.field_schema.credentials,
        configuration=FakeAdapter.field_schema.configuration,
        branch_link=(
            *FakeAdapter.field_schema.branch_link,
            FieldSpec("latitude", FieldType.DECIMAL, "Latitud", required=False, decimal_places=4),
        ),
    )

    def _ensure_store(self, request: EnsureStore) -> ProviderRef:
        self.requests.append(request)
        return super()._ensure_store(request)


def test_AC_INT_39_create_mode_calls_ensure_store(org: Organization) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    Seen.requests.clear()
    with registry_override(Seen):
        link = create(ctx, branch, integration, "create", data={**DATA, "latitude": "-34.6037"})

    [request] = Seen.requests
    assert request.external_key == store_key(integration.pk, branch.pk)
    assert request.name == branch.name
    assert dict(request.data) == {"location": PLACE, "latitude": Decimal("-34.6037")}
    [made] = world.operations
    assert (made.operation, made.created) == (Operation.ENSURE_STORE, True)
    assert made.provider_ref is not None
    assert (link.store_ref, link.store_origin) == (made.provider_ref.value, "created")
    assert BranchLink.objects.unscoped(PLATFORM).get().data == {
        "location": PLACE,
        "latitude": "-34.6037",
    }


def test_AC_INT_39_import_mode_uses_list_stores(org: Organization) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    ref = provider_store()
    link = create(ctx, branch, integration, "import", store_ref=ref.value)
    assert (link.store_ref, link.store_origin) == (ref.value, "imported")
    assert calls() == [Operation.LIST_STORES]


def test_AC_INT_39_import_ref_not_listed_rejected(
    org: Organization, recorded: RecordingSink
) -> None:
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    provider_store()
    with pytest.raises(ValidationError) as error:
        create(ctx, branch, integration, "import", store_ref="STORE-DE-OTRO")
    assert error.value.get_codes() == {"store_ref": ["invalid"]}
    assert "STORE-DE-OTRO" not in str(error.value.detail)
    assert calls() == [Operation.LIST_STORES]
    assert (link_count(), recorded.events) == (0, [])


def test_AC_INT_39_without_pos_management_manual_or_none_no_calls(org: Organization) -> None:
    integration, ctx = new_integration(org, NAME), admin_of(org)
    with registry_override(NO_POS):
        by_hand = create(
            ctx, new_branch(org, "Uno"), integration, "manual", store_ref="STORE-1", data={}
        )
        without = create(ctx, new_branch(org, "Dos"), integration, "none", data=None)
        for mode, ref in (("create", None), ("import", "STORE-1")):
            # Also with data: the mode is what the provider does not have.
            for data in ({}, DATA):
                with pytest.raises(APIException) as error:
                    create(
                        ctx, new_branch(org, f"{mode}{len(data)}"), integration, mode,
                        store_ref=ref, data=data,
                    )  # fmt: skip
                assert refused(error) == (409, "capability_not_supported", None)
    assert (by_hand.store_ref, by_hand.store_origin) == ("STORE-1", "manual")
    assert (without.store_ref, without.store_origin, without.data) == ("", "none", {})
    assert (calls(), link_count()) == ([], 2)


@pytest.mark.parametrize(("mode", "ref"), [("manual", "STORE-1"), ("manual", None), ("none", None)])
def test_AC_INT_39_manual_or_none_with_pos_management_rejected_without_calls(
    org: Organization, recorded: RecordingSink, mode: str, ref: str | None
) -> None:
    """Q-438 a): the adapter can check the Store, so a link never skips it."""
    branch, integration, ctx = new_branch(org), new_integration(org, NAME), admin_of(org)
    with pytest.raises(ValidationError) as error:
        create(ctx, branch, integration, mode, store_ref=ref, data=DATA)
    assert error.value.get_codes() == {"store_mode": ["not_available"]}
    assert (calls(), link_count(), recorded.events) == ([], 0, [])


def test_AC_INT_39_store_name_is_sent_without_unsupported_characters(org: Organization) -> None:
    """Q-437 a): only what the provider gets; neither the ``Branch`` nor the key change."""
    name = "\u200b Kiosco \U0001f468\u200d\U0001f373\u2028 Ñandú\u202e \u200b"
    branch, integration, ctx = new_branch(org, name), new_integration(org, NAME), admin_of(org)
    Seen.requests.clear()
    with registry_override(Seen):
        create(ctx, branch, integration, "create")
    [request] = Seen.requests
    assert request.name == "Kiosco \U0001f468\U0001f373 Ñandú"
    assert request.external_key == store_key(integration.pk, branch.pk)
    assert Branch.objects.unscoped(PLATFORM).get(pk=branch.pk).name == name


def test_RN_INT_23_branch_name_empty_once_clean_rejected_without_calls(org: Organization) -> None:
    """SPEC-02 admits a name of only such characters; nothing is left to send as the name."""
    branch, integration, ctx = (
        new_branch(org, "\u200b\u2060"),
        new_integration(org, NAME),
        admin_of(org),
    )
    with pytest.raises(ValidationError) as error:
        create(ctx, branch, integration, "create")
    assert error.value.get_codes() == {"branch_id": ["invalid"]}
    assert (calls(), link_count()) == ([], 0)
    ref = provider_store()  # an import sends no name
    assert create(ctx, branch, integration, "import", store_ref=ref.value).store_ref == ref.value
