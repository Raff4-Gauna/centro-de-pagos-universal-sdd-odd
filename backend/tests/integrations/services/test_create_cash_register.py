"""Create a cash register ("Caja") (``services/create_cash_register.py``; T-INT-39).

On the real database, with the ``FakeAdapter`` (design.md §4.6): over an active link (AC-INT-19),
``create`` stores what ``ensure_pos`` gives and ``import`` a POS that ``list_pos`` has for the
link's Store; ``manual`` never reaches the provider and is only for an adapter without
``POS_MANAGEMENT`` (AC-INT-35, Q-411, Q-438 a)), and a refusal of the provider stores nothing.
A name or a POS already used is ``test_create_cash_register_conflicts.py``; what an inactive
integration, branch or link does, ``test_create_cash_register_activity.py``. Values are synthetic.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, ClassVar

import pytest
import structlog
from rest_framework.exceptions import APIException, NotFound, ValidationError
from structlog.testing import capture_logs

from apps.common.audit.port import get_sink
from apps.common.audit.sinks import RecordingSink
from apps.common.tenancy.context import TenantContext, UserActor
from apps.common.tenancy.current import tenant_scope
from apps.integrations.domain.external_keys import pos_key
from apps.integrations.engine import (
    EnsurePos,
    ErrorReason,
    IntegrationError,
    Operation,
    ProviderAuthError,
    ProviderNotFound,
    ProviderPos,
    ProviderRateLimited,
    ProviderRef,
    ProviderRejected,
    ProviderUnavailable,
    ProviderUnknown,
    ProviderValidationError,
)
from apps.integrations.models import BranchLink, CashRegister, Integration
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.providers.fake.variants import fake_adapter_class
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.cash_registers import list_cash_registers
from apps.integrations.services.audit import AUDIT_TRIGGERS
from apps.integrations.services.create_cash_register import create_cash_register
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.engine.fake.helpers import fake
from tests.integrations.services.test_create_branch_link import (
    NAME,
    NO_POS,
    calls,
    provider_for,
    provider_store,
    refused,
)
from tests.integrations.services.test_manual_connection_test import admin_of
from tests.integrations.services.test_resolve_context import new_integration, secrets_of
from tests.integrations.test_branch_link_constraints import insert as insert_link
from tests.integrations.test_branch_link_constraints import new_branch
from tests.integrations.test_cash_register_constraints import register_count
from tests.tenancy.locking import PLATFORM, new_org, system_ctx

pytestmark = pytest.mark.django_db

CAJA = "Caja 1"
MODES = ["create", "import", "manual"]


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


def link_to_store(
    org: Organization, branch: str = "Centro", beside: BranchLink | None = None
) -> BranchLink:
    """An active link whose Store exists at the provider (on the integration of ``beside``)."""
    integration = beside.integration if beside else new_integration(org, NAME)
    store = provider_store(key=f"clave-{branch}")  # it forgets the calls made so far
    return insert_link(
        new_branch(org, branch), integration, store_ref=store.value, store_origin="created"
    )


def provider_pos(link: BranchLink, name: str = "Del proveedor", key: str = "otra") -> str:
    """A POS that the link's Store already has at the provider."""
    request = EnsurePos(key, ProviderRef(link.store_ref), name)
    ref = fake(token=secrets_of(NAME)["api_token"]).ensure_pos(request)
    world.operations.clear()
    return ref.value


def create(
    ctx: TenantContext, link: BranchLink, mode: object, name: object = CAJA, **fields: Any
) -> CashRegister:
    """As the route will run it: under the tenant the middleware sets."""
    ids = {"branch_id": link.branch_id, "integration_id": link.integration_id}
    with tenant_scope(ctx):
        return create_cash_register(ctx, **ids, mode=mode, name=name, **fields)


def ref_of(mode: str) -> dict[str, str]:
    return {"provider_ref": "POS-1"} if mode in ("import", "manual") else {}


# --- AC-INT-19 ---


def test_AC_INT_19_create_with_active_link(org: Organization, recorded: RecordingSink) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    with capture_logs() as logs:
        register = create(ctx, link, "create", "  Caja Norte ")

    stored = CashRegister.objects.unscoped(PLATFORM).get()
    assert (stored.pk, stored.organization_id) == (register.pk, org.id)
    assert (stored.branch_id, stored.integration_id) == (link.branch_id, link.integration_id)
    assert (stored.name, stored.origin) == ("Caja Norte", "created")
    assert (stored.is_active, stored.deactivated_at) == (True, None)
    assert isinstance(ctx.actor, UserActor)
    assert stored.created_by_id == ctx.actor.user_id
    with tenant_scope(ctx):
        assert [each.pk for each in list_cash_registers(ctx)] == [register.pk]

    [event] = recorded.events
    assert (event.action, event.organization_id) == ("cash_register.created", org.id)
    assert event.metadata == {"cash_register_id": str(register.pk), "origin": "created"}
    assert AUDIT_TRIGGERS[event.action] is create_cash_register  # type: ignore[index]
    # Neither a secret, nor the name, nor the provider's references.
    for value in (*secrets_of(NAME).values(), "Caja Norte", stored.provider_ref, link.store_ref):
        assert value not in repr(logs) + repr(event)


def test_AC_INT_19_branch_or_integration_of_other_org_not_found(org: Organization) -> None:
    other = new_org("B")
    link, ctx = link_to_store(org), admin_of(org)
    foreign = insert_link(new_branch(other), new_integration(other, "Cuenta B"))
    for branch_id, integration_id in (
        (foreign.branch_id, link.integration_id),
        (link.branch_id, foreign.integration_id),
        (foreign.branch_id, foreign.integration_id),
    ):
        mixed = BranchLink(branch_id=branch_id, integration_id=integration_id)
        for mode in ("create", "guessed"):  # 404 before any other answer
            with pytest.raises(NotFound):
                create(ctx, mixed, mode)
    assert (calls(), register_count()) == ([], 0)


def test_RN_INT_12_mode_name_and_reference_are_checked_without_calls(org: Organization) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    cases: list[tuple[object, object, object, dict[str, list[str]]]] = [
        (None, CAJA, None, {"mode": ["required"]}),
        ("", CAJA, None, {"mode": ["required"]}),
        ("created", CAJA, None, {"mode": ["invalid"]}),
        ("none", CAJA, None, {"mode": ["invalid"]}),
        (3, CAJA, None, {"mode": ["invalid"]}),
        ("create", None, None, {"name": ["required"]}),
        ("create", "  ", None, {"name": ["blank"]}),
        ("create", 7, None, {"name": ["invalid"]}),
        ("create", "x" * 121, None, {"name": ["max_length"]}),
        ("manual", CAJA, None, {"provider_ref": ["required"]}),
        ("import", CAJA, "", {"provider_ref": ["required"]}),
        ("manual", CAJA, 7, {"provider_ref": ["invalid"]}),
        ("manual", CAJA, "con espacio", {"provider_ref": ["invalid"]}),
        ("manual", CAJA, "x" * 129, {"provider_ref": ["invalid"]}),
        ("create", CAJA, "POS-1", {"provider_ref": ["unknown_field"]}),
        (None, None, None, {"mode": ["required"], "name": ["required"]}),
        ("manual", None, None, {"name": ["required"], "provider_ref": ["required"]}),
    ]
    for mode, name, ref, codes in cases:
        with provider_for(str(mode)), pytest.raises(ValidationError) as error:
            create(ctx, link, mode, name, provider_ref=ref)
        assert error.value.get_codes() == codes, (mode, name, ref)
    assert (calls(), register_count()) == ([], 0)


def test_RN_INT_12_register_is_created_by_a_user(org: Organization) -> None:
    link = link_to_store(org)
    with pytest.raises(TypeError):
        create(system_ctx(org.id), link, "create")
    assert register_count() == 0


# --- AC-INT-35 ---


class Seen(FakeAdapter):
    """Keeps what the POS operations were asked for."""

    requests: ClassVar[list[EnsurePos]] = []
    stores: ClassVar[list[ProviderRef | None]] = []

    def _ensure_pos(self, request: EnsurePos) -> ProviderRef:
        self.requests.append(request)
        return super()._ensure_pos(request)

    def _list_pos(self, store_ref: ProviderRef | None) -> tuple[ProviderPos, ...]:
        self.stores.append(store_ref)
        return super()._list_pos(store_ref)


def test_AC_INT_35_create_mode_calls_ensure_pos(org: Organization) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    Seen.requests.clear()
    with registry_override(Seen):
        register = create(ctx, link, "create", " Caja 1 ")

    key = pos_key(link.integration_id, link.branch_id, CAJA)
    assert Seen.requests == [EnsurePos(key, ProviderRef(link.store_ref), CAJA)]
    [made] = world.operations
    assert (made.operation, made.created) == (Operation.ENSURE_POS, True)
    assert made.provider_ref is not None
    assert (register.provider_ref, register.origin) == (made.provider_ref.value, "created")


def test_AC_INT_35_import_mode_uses_list_pos(org: Organization) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    ref = provider_pos(link)
    Seen.stores.clear()
    with registry_override(Seen):
        register = create(ctx, link, "import", provider_ref=ref)
    assert (register.provider_ref, register.origin) == (ref, "imported")
    assert (register.name, calls()) == (CAJA, [Operation.LIST_POS])
    assert Seen.stores == [ProviderRef(link.store_ref)]  # the provider filters, not the Hub


def test_AC_INT_35_import_ref_not_in_the_links_store_rejected(
    org: Organization, recorded: RecordingSink
) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    provider_pos(link)
    of_other_store = provider_pos(link_to_store(org, "Sur", beside=link), key="sur")
    for ref in ("POS-DE-OTRO", of_other_store):
        world.operations.clear()
        with pytest.raises(ValidationError) as error:
            create(ctx, link, "import", provider_ref=ref)
        assert error.value.get_codes() == {"provider_ref": ["invalid"]}
        assert ref not in str(error.value.detail)
        assert calls() == [Operation.LIST_POS]
    assert (register_count(), recorded.events) == (0, [])


def test_AC_INT_35_manual_without_pos_management_no_calls(org: Organization) -> None:
    link, ctx = insert_link(new_branch(org), new_integration(org, NAME)), admin_of(org)
    with registry_override(NO_POS):
        register = create(ctx, link, "manual", provider_ref="POS-1")
    assert (register.provider_ref, register.origin) == ("POS-1", "manual")
    assert (calls(), register_count()) == ([], 1)


@pytest.mark.parametrize("mode", ["create", "import"])
def test_AC_INT_35_create_or_import_without_capability_409(
    org: Organization, recorded: RecordingSink, mode: str
) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    with registry_override(NO_POS), pytest.raises(APIException) as error:
        create(ctx, link, mode, **ref_of(mode))
    assert refused(error) == (409, "capability_not_supported", None)
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


@pytest.mark.parametrize("ref", ["POS-1", None])
def test_AC_INT_35_manual_with_pos_management_rejected_without_calls(
    org: Organization, recorded: RecordingSink, ref: str | None
) -> None:
    """Q-438 a): the adapter can check the POS, so a register never skips it."""
    link, ctx = link_to_store(org), admin_of(org)
    with pytest.raises(ValidationError) as error:
        create(ctx, link, "manual", provider_ref=ref)
    assert error.value.get_codes() == {"mode": ["not_available"]}
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


def test_AC_INT_35_pos_name_is_sent_without_unsupported_characters(org: Organization) -> None:
    """Q-437 a): only what the provider gets; neither the register nor the key change."""
    name = "\u200b Caja \U0001f468\u200d\U0001f373\u2028 Ñandú\u202e \u200b"
    link, ctx = link_to_store(org), admin_of(org)
    Seen.requests.clear()
    with registry_override(Seen):
        create(ctx, link, "create", name)
    [request] = Seen.requests
    assert request.name == "Caja \U0001f468\U0001f373 Ñandú"
    assert request.external_key == pos_key(link.integration_id, link.branch_id, name)
    assert CashRegister.objects.unscoped(PLATFORM).get().name == name


def test_RN_INT_12_name_empty_once_clean_rejected_without_calls(
    org: Organization, recorded: RecordingSink
) -> None:
    """Q-441 a): nothing is left to send as the name of the POS."""
    link, ctx, name = link_to_store(org), admin_of(org), "\u200b\u2060"
    with pytest.raises(ValidationError) as error:
        create(ctx, link, "create", name)
    assert error.value.get_codes() == {"name": ["invalid"]}
    assert (calls(), register_count(), recorded.events) == ([], 0, [])
    ref = provider_pos(link)  # an import sends no name
    assert create(ctx, link, "import", name, provider_ref=ref).name == name


@pytest.mark.parametrize("mode", ["create", "import"])
def test_RN_INT_12_link_without_store_never_calls_the_provider(
    org: Organization, recorded: RecordingSink, mode: str
) -> None:
    """Q-442 a): a link older than the ``POS_MANAGEMENT`` of its adapter."""
    link, ctx = insert_link(new_branch(org), new_integration(org, NAME)), admin_of(org)
    with pytest.raises(ValidationError) as error:
        create(ctx, link, mode, **ref_of(mode))
    assert error.value.get_codes() == {"mode": ["not_available"]}
    assert (calls(), register_count(), recorded.events) == ([], 0, [])


@pytest.mark.parametrize(
    ("raised", "answer"),
    [
        (ProviderUnavailable(provider_code="fake"), (503, "provider_unavailable", None)),
        (ProviderRateLimited(provider_code="fake"), (503, "provider_unavailable", None)),
        (
            ProviderUnknown(provider_code="fake", reason=ErrorReason.EXISTENCE_AMBIGUOUS),
            (503, "provider_unavailable", None),
        ),
        (ProviderValidationError(provider_code="fake"), "provider_validation"),
        (ProviderRejected(provider_code="fake"), "provider_rejected"),
        (ProviderNotFound(provider_code="fake"), "provider_not_found"),
        (ProviderAuthError(provider_code="fake"), "auth_invalid"),
    ],
    ids=lambda value: str(value),
)
def test_RN_INT_12_provider_error_stores_nothing(
    org: Organization, recorded: RecordingSink, raised: IntegrationError, answer: Any
) -> None:
    expected = answer if isinstance(answer, tuple) else (409, "provider_rejected", answer)
    link, ctx = link_to_store(org), admin_of(org)
    world.script(Operation.ENSURE_POS, raised)
    with pytest.raises(APIException) as error:
        create(ctx, link, "create")
    assert refused(error) == expected
    if expected[0] == 503:
        assert getattr(error.value, "wait", 0) > 0
    assert register_count() == 0
    stored = Integration.objects.unscoped(PLATFORM).get(pk=link.integration_id)
    is_auth = isinstance(raised, ProviderAuthError)  # provider_session marks it (RN-INT-21)
    assert (stored.connection_status == "credentials_invalid") is is_auth
    assert [str(event.action) for event in recorded.events] == (
        ["integration.connection_status_changed"] if is_auth else []
    )


def test_AC_INT_35_too_many_pos_to_import_rejected(org: Organization) -> None:
    link, ctx = link_to_store(org), admin_of(org)
    ref = provider_pos(link)
    provider_pos(link, "Otro", "segunda")
    with registry_override(fake_adapter_class(list_limit=1)), pytest.raises(APIException) as error:
        create(ctx, link, "import", provider_ref=ref)
    assert refused(error) == (409, "provider_rejected", "too_many_resources")
    assert register_count() == 0
