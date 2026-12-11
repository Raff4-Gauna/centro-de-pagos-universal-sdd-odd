"""``GET /api/integration-providers/`` and the prod check of the fake (RF-INT-01; T-INT-21).

AC-INT-27: with the ``FakeAdapter`` registered and its flag on, an ``owner`` or an ``admin`` gets
``fake`` with every field as the adapter declares it, in declared order, and no value of any
integration. AC-INT-26: with the flag off (the default) the provider is not in the catalog.
AC-INT-11: ``operator`` and ``viewer`` get ``403``. RNF-INT-07: in prod a registered ``fake`` is a
system check error. "Provider without a flag" is AC-ENG-29 (``engine/test_loading.py``). Values
are synthetic.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.authz.roles import Role
from apps.common.tenancy.context import OrgStatus
from apps.identity.models import User
from apps.integrations import checks
from apps.integrations.providers.fake.adapter import FakeAdapter
from apps.integrations.selectors.catalog import enabled_provider
from apps.tenancy.models import Organization
from tests.fakes.engine import registry_override
from tests.integrations.test_credential_set_constraints import insert as insert_credentials
from tests.integrations.test_integration_constraints import insert
from tests.tenancy.api.probe import add_member, as_member, new_org, new_user
from tests.tenancy.locking import set_status

pytestmark = pytest.mark.django_db

CATALOG = "/api/integration-providers/"
FAKE_FLAG = "INTEGRATIONS_PROVIDER_FAKE"
SPEC_KEYS = {
    "name",
    "type",
    "label",
    "required",
    "secret",
    "help_text",
    "pattern",
    "max_length",
    "choices",
    "min_value",
    "max_value",
    "decimal_places",
}


def field(name: str, type_: str, label: str, **declared: Any) -> dict[str, Any]:
    """A field of the catalog with the defaults of ``FieldSpec`` (SPEC-03 design §3.6)."""
    defaults: dict[str, Any] = {
        "required": True,
        "secret": False,
        "help_text": "",
        "pattern": None,
        "max_length": None,
        "choices": [],
        "min_value": None,
        "max_value": None,
        "decimal_places": None,
    }
    return {"name": name, "type": type_, "label": label, **defaults, **declared}


# FakeAdapter's declaration, written out again: the catalog must carry it as is.
FAKE_ENTRY = {
    "provider_code": "fake",
    "display_name": "Proveedor de prueba",
    "environments": ["production", "test"],
    "capabilities": [
        "cancel_charge",
        "payment_status",
        "pos_management",
        "pos_payment",
        "qr_payment",
        "refund",
        "webhooks",
    ],
    "fields": {
        "credentials": [
            field(
                "api_token",
                "string",
                "Token de acceso",
                secret=True,
                help_text="Empieza con fake- y sigue con 4 a 64 letras, números o guiones.",
                pattern=r"fake-[A-Za-z0-9-]{4,64}",
            ),
            field("webhook_secret", "string", "Clave de avisos", required=False, secret=True),
        ],
        "configuration": [
            field("statement_label", "string", "Texto del resumen", required=False, max_length=22),
            field(
                "max_items",
                "integer",
                "Máximo de ítems",
                required=False,
                min_value=1,
                max_value=100,
            ),
            field(
                "amount_hint",
                "decimal",
                "Monto sugerido",
                required=False,
                min_value="0",
                max_value="100",
                decimal_places=2,
            ),
        ],
        "branch_link": [field("location", "string", "Ubicación")],
    },
}


@pytest.fixture(autouse=True)
def no_cached_loggers() -> Iterator[None]:
    """These requests run before ``tests/tenancy``: they must not cache loggers (see T-INT-13)."""
    previous = structlog.get_config()["cache_logger_on_first_use"]
    structlog.configure(cache_logger_on_first_use=False)
    yield
    structlog.configure(cache_logger_on_first_use=previous)


@pytest.fixture
def fake_registered() -> Iterator[None]:
    with registry_override(FakeAdapter):
        yield


@pytest.fixture
def org_a() -> Organization:
    return new_org("A")


def member(organization: Organization, role: Role) -> User:
    user = new_user(f"{role.value}-{uuid.uuid4().hex[:8]}")
    add_member(organization, user, role)
    return user


def catalog(client: Client, user: User, organization: Organization) -> Any:
    return client.get(CATALOG, headers=as_member(user, organization.id))


def flag(settings: SettingsWrapper, on: bool) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, FAKE_FLAG: on}


# --- AC-INT-27 ---


@pytest.mark.usefixtures("fake_registered")
def test_AC_INT_27_catalog_lists_fake_with_declared_fields(
    client: Client, settings: SettingsWrapper, org_a: Organization
) -> None:
    flag(settings, True)
    # An integration of A with values in its configuration and its credentials: none may leak.
    integration = insert(org_a, configuration={"statement_label": "texto-de-la-cuenta"})
    insert_credentials(integration, public_fields={"public_key": "clave-publica-de-la-cuenta"})

    for role in (Role.OWNER, Role.ADMIN):
        response = catalog(client, member(org_a, role), org_a)

        assert response.status_code == 200, role
        assert response.json() == [FAKE_ENTRY]
        sections = response.json()[0]["fields"].values()
        assert all(set(spec) == SPEC_KEYS for section in sections for spec in section)
        assert "de-la-cuenta" not in response.content.decode()


@pytest.mark.usefixtures("fake_registered")
def test_AC_INT_27_suspended_organization_still_reads_the_catalog(
    client: Client, settings: SettingsWrapper, org_a: Organization
) -> None:
    flag(settings, True)
    owner = member(org_a, Role.OWNER)
    set_status(org_a, OrgStatus.SUSPENDED)

    response = catalog(client, owner, org_a)

    assert (response.status_code, response.json()) == (200, [FAKE_ENTRY])


# --- AC-INT-26 ---


@pytest.mark.usefixtures("fake_registered")
def test_AC_INT_26_flag_off_hides_provider(
    client: Client, settings: SettingsWrapper, org_a: Organization
) -> None:
    owner = member(org_a, Role.OWNER)
    flag(settings, False)

    hidden = catalog(client, owner, org_a)
    flag(settings, True)
    shown = catalog(client, owner, org_a)

    assert (hidden.status_code, hidden.json()) == (200, [])
    assert [entry["provider_code"] for entry in shown.json()] == ["fake"]


def test_AC_INT_26_unregistered_provider_is_not_listed(
    client: Client, settings: SettingsWrapper, org_a: Organization
) -> None:
    flag(settings, True)  # the flag alone does not make a provider exist (RN-INT-02)

    with registry_override():
        response = catalog(client, member(org_a, Role.OWNER), org_a)

    assert (response.status_code, response.json()) == (200, [])


def test_AC_INT_26_enabled_provider_needs_registry_and_flag(settings: SettingsWrapper) -> None:
    """What the create service asks (T-INT-24): registered and flag on, else ``None``."""
    with registry_override(FakeAdapter):
        flag(settings, False)
        off = enabled_provider("fake")
        flag(settings, True)
        on, unknown = enabled_provider("fake"), enabled_provider("otro")
    with registry_override():
        unregistered = enabled_provider("fake")

    assert (off, on, unknown, unregistered) == (None, FakeAdapter, None, None)


# --- AC-INT-11 ---


@pytest.mark.usefixtures("fake_registered")
def test_AC_INT_11_operator_viewer_get_403_on_catalog(
    client: Client, settings: SettingsWrapper, org_a: Organization
) -> None:
    flag(settings, True)

    for role in (Role.OPERATOR, Role.VIEWER):
        response = catalog(client, member(org_a, role), org_a)

        assert response.status_code == 403, role
        assert response.json()["code"] == "forbidden"
        assert "fake" not in response.content.decode()


# --- RNF-INT-07 ---


def test_RNF_INT_07_prod_check_rejects_fake(settings: SettingsWrapper) -> None:
    settings.INTEGRATIONS_REJECT_TEST_KEYRING = True  # what prod.py turns on

    with registry_override(FakeAdapter):
        in_prod = checks.check_no_fake_provider_in_prod(None)
    with registry_override():
        without_fake = checks.check_no_fake_provider_in_prod(None)
    settings.INTEGRATIONS_REJECT_TEST_KEYRING = False
    with registry_override(FakeAdapter):
        outside_prod = checks.check_no_fake_provider_in_prod(None)

    assert [error.id for error in in_prod] == [checks.FAKE_PROVIDER_IN_PROD]
    assert "fake" in in_prod[0].msg
    assert (without_fake, outside_prod) == ([], [])
