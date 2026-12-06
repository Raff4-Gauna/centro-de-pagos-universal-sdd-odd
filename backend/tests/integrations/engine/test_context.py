"""``IntegrationContext`` and ``Credentials`` (SPEC-03, design §3.12 rows 10-11, §7). No DB."""

from __future__ import annotations

import copy
import json
import logging
import pickle
from collections.abc import Mapping
from dataclasses import FrozenInstanceError, asdict
from uuid import UUID

import pytest
import structlog
from structlog.testing import capture_logs

from apps.common.domain.redaction import redact_mapping
from apps.integrations.engine import (
    ContractValueError,
    Credentials,
    IntegrationContext,
    ProviderEnvironment,
)
from apps.integrations.models.integration import IntegrationEnvironment

# Built at runtime (gitleaks, ruff S105): no source line spells a whole value.
FAKE_VALUE = "fake-secret-" + "token"
FAKE_FIELD = "access_" + "key"


def make_context(account_id: str | None = "fake-account-1") -> IntegrationContext:
    return IntegrationContext(
        integration_id=UUID(int=1),
        organization_id=UUID(int=2),
        environment=ProviderEnvironment.TEST,
        account_id=account_id,
        credentials=Credentials({FAKE_FIELD: FAKE_VALUE, "client_id": "fake-client"}),
        configuration={"store_name": "fake-store"},
    )


def test_AC_ENG_05_token_absent_from_repr_logs_and_exceptions(
    caplog: pytest.LogCaptureFixture,
) -> None:
    context = make_context()
    caplog.set_level(logging.DEBUG)
    texts = [repr(context), str(context), repr(context.credentials), str(context.credentials)]
    with capture_logs() as logs:
        structlog.get_logger("tests.engine").info(
            "test.careless", context=context, credentials=context.credentials
        )
    logging.getLogger("tests.engine").info("careless %r %s", context, context.credentials)
    texts += [caplog.text, repr(logs), json.dumps(redact_mapping(logs[0]))]
    for attempt in (
        lambda: context.credentials.get("missing"),
        lambda: pickle.dumps(context),
        lambda: json.dumps(context.credentials),
        lambda: copy.deepcopy(context),
        lambda: asdict(context),
    ):
        with pytest.raises((KeyError, TypeError)) as raised:
            attempt()
        texts += [str(raised.value), repr(raised.value)]
    assert context.credentials.get(FAKE_FIELD) == FAKE_VALUE
    for text in texts:
        assert FAKE_VALUE not in text


def test_AC_ENG_27_credentials_pickle_json_and_copy_fail() -> None:
    credentials = make_context().credentials
    for attempt in (
        lambda: pickle.dumps(credentials),
        lambda: json.dumps(credentials),
        lambda: json.dumps({"credentials": credentials}),
        lambda: copy.copy(credentials),
        lambda: copy.deepcopy(credentials),
    ):
        with pytest.raises(TypeError):
            attempt()
    assert repr(credentials) == str(credentials) == "<Credentials>"


def test_AC_ENG_27_context_exposes_account_id_or_none() -> None:
    assert make_context().account_id == "fake-account-1"
    assert make_context(account_id=None).account_id is None
    with pytest.raises(ContractValueError):
        make_context(account_id="with space")


def test_RN_ENG_08_credentials_is_not_a_mapping() -> None:
    credentials = make_context().credentials
    assert not isinstance(credentials, Mapping)
    assert credentials.names() == frozenset({FAKE_FIELD, "client_id"})
    assert credentials.get("client_id") == "fake-client"
    with pytest.raises(TypeError):
        credentials[FAKE_FIELD]  # type: ignore[index]
    with pytest.raises(TypeError):
        iter(credentials)  # type: ignore[call-overload]
    with pytest.raises(AttributeError):
        credentials.extra = "x"
    with pytest.raises(AttributeError):
        del credentials._values
    with pytest.raises(AttributeError):
        credentials.__init__({FAKE_FIELD: "other"})  # type: ignore[misc]
    assert credentials.get(FAKE_FIELD) == FAKE_VALUE
    with pytest.raises(TypeError):
        Credentials({FAKE_FIELD: 1})  # type: ignore[dict-item]


def test_RN_ENG_03_environment_values_match_integration_environment() -> None:
    assert {member.value for member in ProviderEnvironment} == {
        member.value for member in IntegrationEnvironment
    }
    with pytest.raises(ContractValueError):
        IntegrationContext(
            integration_id=UUID(int=1),
            organization_id=UUID(int=2),
            environment="test",  # type: ignore[arg-type]
            account_id=None,
            credentials=Credentials({}),
            configuration={},
        )


def test_RN_ENG_03_configuration_is_read_only() -> None:
    source = {"store_name": "fake-store"}
    context = IntegrationContext(
        integration_id=UUID(int=1),
        organization_id=UUID(int=2),
        environment=ProviderEnvironment.PRODUCTION,
        account_id=None,
        credentials=Credentials({}),
        configuration=source,
    )
    source["store_name"] = "changed"
    assert context.configuration["store_name"] == "fake-store"
    with pytest.raises(TypeError):
        context.configuration["store_name"] = "x"  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        context.account_id = "fake-account-2"  # type: ignore[misc]
