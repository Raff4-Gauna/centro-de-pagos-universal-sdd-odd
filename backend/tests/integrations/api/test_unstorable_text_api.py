"""A text PostgreSQL cannot keep is ``400`` on its field, in every section (RN-INT-07; T-INT-38).

``credentials`` and ``configuration`` of ``POST /api/integrations/``, ``PATCH`` and ``PUT
…/credentials/``; the link's ``data`` is ``test_branch_links_create_api.py``. The provider is never
called and nothing changes. So is the ``name`` of an integration and of a register, and a key that
is not valid UTF-8 is an ``unknown_field`` that is not echoed. Values are synthetic.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from pytest_django.fixtures import Settings as SettingsWrapper

from apps.common.authz.roles import Role
from apps.integrations.models import Integration
from apps.integrations.providers.fake.world import world
from apps.integrations.selectors.catalog import provider_flag
from tests.integrations.api.test_cash_registers_lifecycle import register_of
from tests.integrations.api.test_webhook_key_regenerate import member, no_cached_loggers
from tests.integrations.services.test_create_branch_link import NAME, fake_registered
from tests.integrations.services.test_resolve_context import new_integration
from tests.tenancy.api.probe import PLATFORM, as_member, new_org

pytestmark = pytest.mark.django_db

__all__ = ["fake_registered", "no_cached_loggers"]

CREATE = {
    "provider_code": "fake",
    "name": "Otra",
    "environment": "test",
    "credentials": {"api_token": "fake-cuenta-nueva"},
}


@pytest.mark.parametrize("bad", ["\x00", "\ud800"], ids=["nul", "surrogate"])
def test_RN_INT_07_unstorable_text_is_400_on_its_field(
    client: Client, settings: SettingsWrapper, bad: str
) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    org = new_org("A")
    integration, headers = new_integration(org, NAME), as_member(member(org, Role.OWNER), org.id)
    text = f"a{bad}b"
    credentials = {"api_token": "fake-cuenta-nueva", "webhook_secret": text}
    configuration = {"statement_label": text}
    one = f"/api/integrations/{integration.pk}/"
    requests: list[tuple[Any, str, dict[str, Any], set[str]]] = [
        (
            client.post,
            "/api/integrations/",
            {**CREATE, "credentials": credentials, "configuration": configuration},
            {"credentials.webhook_secret", "configuration.statement_label"},
        ),
        (client.patch, one, {"configuration": configuration}, {"configuration.statement_label"}),
        (
            client.put,
            f"{one}credentials/",
            {"credentials": credentials},
            {"credentials.webhook_secret"},
        ),
    ]
    for send, path, body, fields in requests:
        response = send(path, data=body, content_type="application/json", headers=headers)
        assert response.status_code == 400
        assert {(each["field"], each["code"]) for each in response.json()["errors"]} == {
            (field, "invalid") for field in fields
        }
    assert world.operations == []
    assert Integration.objects.unscoped(PLATFORM).count() == 1


@pytest.mark.parametrize("bad", ["\x00", "\ud800"], ids=["nul", "surrogate"])
def test_RN_INT_01_unstorable_name_is_400_invalid(
    client: Client, settings: SettingsWrapper, bad: str
) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    org = new_org("A")
    integration, register = new_integration(org, NAME), register_of(org)
    headers = as_member(member(org, Role.OWNER), org.id)
    name = {"name": f"Otra{bad}"}
    requests: list[tuple[Any, str, dict[str, Any]]] = [
        (client.post, "/api/integrations/", {**CREATE, **name}),
        (client.patch, f"/api/integrations/{integration.pk}/", name),
        (client.patch, f"/api/cash-registers/{register.pk}/", name),
    ]
    for send, path, body in requests:
        response = send(path, data=body, content_type="application/json", headers=headers)
        assert response.status_code == 400
        [error] = response.json()["errors"]
        assert (error["field"], error["code"]) == ("name", "invalid")
    assert world.operations == []


def test_RN_INT_07_key_that_is_not_utf8_is_an_unnamed_unknown_field(
    client: Client, settings: SettingsWrapper
) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, provider_flag("fake"): True}
    org = new_org("A")
    integration, register = new_integration(org, NAME), register_of(org)
    headers = as_member(member(org, Role.OWNER), org.id)
    for send, path, body in (
        (client.post, "/api/integrations/", CREATE),
        (client.patch, f"/api/integrations/{integration.pk}/", {"name": "Otra"}),
        (client.patch, f"/api/cash-registers/{register.pk}/", {"name": "Otra"}),
    ):
        payload = {**body, "a\ud800": "x"}
        response = send(path, data=payload, content_type="application/json", headers=headers)
        assert response.status_code == 400
        [error] = response.json()["errors"]
        assert (error["field"], error["code"]) == ("non_field_errors", "unknown_field")
    assert world.operations == []
    assert Integration.objects.unscoped(PLATFORM).get(pk=integration.pk).name == NAME
