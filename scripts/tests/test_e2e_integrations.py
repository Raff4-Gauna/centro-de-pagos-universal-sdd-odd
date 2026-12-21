"""AC-INT-01/33/35 (T-INT-52): the steps of ``scripts/e2e_integrations.py``, against a fake stack.

Each test breaks one behaviour of the healthy ``IntegrationsStack`` and expects the step that
fails, without the token of the run nor a link, a cookie or an email in the output.
"""

from __future__ import annotations

import re
from typing import Any

import e2e_integrations
import e2e_login
import e2e_tenancy
import pytest
from e2e_integrations_fakes import INTEGRATIONS, IntegrationsStack, user_id
from test_e2e_tenancy import APP, LEAK_MARK, MANAGE, OPERATOR, RUN


@pytest.fixture
def stack(monkeypatch: pytest.MonkeyPatch) -> IntegrationsStack:
    fake = IntegrationsStack()
    monkeypatch.setattr(e2e_login, "send", fake.send)
    monkeypatch.setattr(e2e_tenancy, "run_manage", fake.run_manage)
    return fake


def run_e2e(stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    argv = ["--manage", MANAGE, "--operator", OPERATOR, "--frontend-url", APP, "--run-id", RUN]
    code = e2e_integrations.main(argv)
    captured = capsys.readouterr()
    output = captured.out + captured.err
    assert LEAK_MARK not in output, "a link or a cookie was printed"
    assert "@example.test" not in output, "an email was printed"
    assert stack.token is None or stack.token not in output, "the token was printed"
    return code, output


def assert_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str], step: str, *details: str
) -> None:
    code, output = run_e2e(stack, capsys)
    assert code == 1
    assert f"e2e failed [{step}]" in output
    for detail in details:
        assert detail in output


def posts(stack: IntegrationsStack, suffix: str) -> list[tuple[str, str]]:
    return [(m, u) for m, u, _, _ in stack.requests if u.endswith(suffix) and m != "GET"]


def test_AC_INT_01_smoke_create(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    code, output = run_e2e(stack, capsys)

    assert code == 0
    assert output.splitlines()[-1] == "e2e passed"
    for step in ("org", "owner", "admin", "catalog", "create", "list", "test-connection"):
        assert f"e2e ok [{step}]" in output
    org = next(iter(stack.orgs))
    assert stack.orgs[org][f"e2e-admin-{RUN}@example.test"] == "admin"
    admin = user_id(f"e2e-admin-{RUN}@example.test")
    assert stack.integration["management"]["created_by_id"] == admin
    assert stack.token is not None
    assert stack.token.startswith("fake-e2e-")
    assert len(posts(stack, INTEGRATIONS)) == 1


def test_AC_INT_01_a_token_per_run() -> None:
    first, second = (e2e_integrations.new_token(RUN) for _ in range(2))

    assert first != second  # a second run on the same stack is a new provider account
    assert re.fullmatch(r"fake-[A-Za-z0-9-]{4,64}", first)  # the FakeAdapter's pattern


def test_AC_INT_01_the_fake_provider_not_enabled_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.fake_enabled = False

    assert_fails(stack, capsys, "catalog", "FEATURE_INTEGRATIONS_PROVIDER_FAKE")
    assert posts(stack, INTEGRATIONS) == []


def test_AC_INT_01_a_connection_test_that_fails_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.test_result = "connection_error"

    assert_fails(stack, capsys, "create", "connection_error")


def test_AC_INT_01_the_token_in_a_response_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.echo_token = True

    assert_fails(stack, capsys, "create", "carries the token")


def test_AC_INT_01_another_creator_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.creator_is_other = True

    code, output = run_e2e(stack, capsys)

    assert code == 1
    assert "e2e failed [create]: management.created_by_id is another value" in output
    assert user_id(f"e2e-admin-{RUN}@example.test") not in output  # no id is echoed


def test_AC_INT_35_smoke_cash_register(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    code, output = run_e2e(stack, capsys)

    assert code == 0
    for step in ("branch", "link", "cash-register", "provider-pos", "import-taken"):
        assert f"e2e ok [{step}]" in output
    [register] = stack.registers
    assert register["origin"] == "created"
    assert register["provider_ref"] == stack.pos[0]
    assert stack.adapter_calls.count("ensure_pos") == 1
    assert len(posts(stack, "/api/cash-registers/")) == 2  # create, and the refused import


def test_AC_INT_35_a_pos_the_provider_does_not_list_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.pos_unlisted = True

    assert_fails(stack, capsys, "provider-pos", "not listed")


def test_AC_INT_35_importing_a_taken_pos_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.import_accepted = True

    assert_fails(stack, capsys, "import-taken", "expected 409, got HTTP 201")


def test_AC_INT_33_smoke_disconnect(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    code, output = run_e2e(stack, capsys)

    assert code == 0
    for step in ("disconnect", "kept", "no-delete", "reactivate-empty", "reactivate"):
        assert f"e2e ok [{step}]" in output
    assert stack.integration["status"] == "active"
    assert len(posts(stack, "/disconnect/")) == 1
    assert len(posts(stack, "/reactivate/")) == 2  # without a set (refused), then with one
    deletes = [m for m, _ in posts(stack, f"{stack.integration['id']}/")]
    assert deletes == ["DELETE"]
    assert stack.registers[0]["is_active"] is True


def test_AC_INT_33_credentials_left_after_disconnect_fail(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.disconnect_keeps_set = True

    assert_fails(stack, capsys, "disconnect", "credentials")


def test_AC_INT_33_a_register_changed_by_disconnect_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.disconnect_drops_registers = True

    assert_fails(stack, capsys, "kept", "registers")


def test_AC_INT_33_a_delete_that_answers_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.delete_allowed = True

    assert_fails(stack, capsys, "no-delete", "expected 405, got HTTP 204")


def test_AC_INT_33_reactivating_without_a_set_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.reactivate_without_set = True

    assert_fails(stack, capsys, "reactivate-empty", "expected 400, got HTTP 200")


@pytest.mark.parametrize(
    ("broken", "value", "step", "detail"),
    [
        ("token_in_header", True, "create", "carries the token"),
        ("unlisted", True, "list", "not listed"),
        ("tested_account", "fake-acct-2", "test-connection", "account_id"),
    ],
)
def test_AC_INT_01_a_broken_creation_fails(
    stack: IntegrationsStack,
    capsys: pytest.CaptureFixture[str],
    broken: str,
    value: object,
    step: str,
    detail: str,
) -> None:
    setattr(stack, broken, value)

    assert_fails(stack, capsys, step, detail)


def test_AC_INT_35_a_refused_import_that_creates_a_register_fails(
    stack: IntegrationsStack, capsys: pytest.CaptureFixture[str]
) -> None:
    stack.refused_import_saves = True

    assert_fails(stack, capsys, "import-taken", "a refused import created a register")


@pytest.mark.parametrize(
    ("broken", "value", "step", "detail"),
    [
        ("disconnected_as", {"status": "inactive"}, "disconnect", "status is 'inactive'"),
        (
            "disconnected_as",
            {"status": "disconnected", "connection_status": "connected"},
            "disconnect",
            "connection_status is 'connected'",
        ),
        ("disconnected_account", "fake-acct-2", "disconnect", "management.account_id"),
        ("disconnect_drops_links", True, "kept", "the links changed"),
        ("refused_reactivation_activates", True, "reactivate-empty", "status is 'active'"),
        ("reactivated_account", "fake-acct-2", "reactivate", "management.account_id"),
    ],
)
def test_AC_INT_33_a_broken_disconnection_fails(
    stack: IntegrationsStack,
    capsys: pytest.CaptureFixture[str],
    broken: str,
    value: object,
    step: str,
    detail: str,
) -> None:
    setattr(stack, broken, value)

    assert_fails(stack, capsys, step, detail)


FAILED_TEST = {"connection_test": {"result": "connection_error"}}
TAMPERED = [
    ("GET", "-providers/", {"capabilities": []}, "catalog", "does not declare"),
    ("POST", INTEGRATIONS, FAILED_TEST, "create", "connection_test.result"),
    ("POST", INTEGRATIONS, {"status": "inactive"}, "create", "status is"),
    ("POST", INTEGRATIONS, {"connection_status": "unverified"}, "create", "connection_status"),
    ("POST", INTEGRATIONS, {"management": {"account_id": None}}, "create", "is unknown"),
    (
        "POST",
        "/test-connection/",
        {"connection_status": "unverified"},
        "test-connection",
        "connection_status",
    ),
    ("POST", "/branch-links/", {"store_origin": "manual"}, "link", "store_origin"),
    ("POST", "/branch-links/", {"store_ref": ""}, "link", "no Store"),
    ("POST", "/cash-registers/", {"origin": "manual"}, "cash-register", "origin"),
    ("POST", "/cash-registers/", {"is_active": False}, "cash-register", "is_active"),
    ("POST", "/cash-registers/", {"provider_ref": ""}, "cash-register", "no POS"),
    ("POST", "/cash-registers/", {"code": "other"}, "import-taken", "code is 'other'"),
    ("POST", "/reactivate/", {"code": "other"}, "reactivate-empty", "code is 'other'"),
    ("POST", "/reactivate/", FAILED_TEST, "reactivate", "connection_test.result"),
    ("POST", "/reactivate/", {"status": "inactive"}, "reactivate", "status is"),
]


@pytest.mark.parametrize(("method", "ending", "changes", "step", "detail"), TAMPERED)
def test_AC_INT_01_33_35_an_answer_with_a_wrong_field_fails(
    stack: IntegrationsStack,
    capsys: pytest.CaptureFixture[str],
    method: str,
    ending: str,
    changes: dict[str, Any],
    step: str,
    detail: str,
) -> None:
    stack.tampered = {(method, ending): changes}

    assert_fails(stack, capsys, step, detail)


MALFORMED: list[tuple[str, dict[str, Any] | str, str, str]] = [
    ("POST", "7", "create", "the answer is not JSON"),
    ("POST", "", "create", "the answer is not JSON"),
    ("POST", "{}", "create", "the answer has no connection_test.result"),
    ("POST", {"connection_test": None}, "create", "the answer has no connection_test.result"),
    ("GET", "[]", "list", "not one page of results"),
    ("GET", {"results": None}, "list", "not one page of results"),
    ("GET", {"next": f"{APP}{INTEGRATIONS}?page=2"}, "list", "not one page of results"),
    ("GET", {"results": ["x"]}, "list", "a row is not an object"),
]


@pytest.mark.parametrize(("method", "answer", "step", "detail"), MALFORMED)
def test_AC_INT_01_a_malformed_answer_fails(
    stack: IntegrationsStack,
    capsys: pytest.CaptureFixture[str],
    method: str,
    answer: dict[str, Any] | str,
    step: str,
    detail: str,
) -> None:
    stack.tampered = {(method, INTEGRATIONS): answer}

    assert_fails(stack, capsys, step, detail)


@pytest.mark.parametrize(
    "argv",
    [
        ["--operator", OPERATOR],
        ["--manage", MANAGE],
        ["--manage", "", "--operator", OPERATOR],
        ["--manage", MANAGE, "--operator", "no-at-sign"],
        ["--manage", MANAGE, "--operator", OPERATOR, "--run-id", "Bad-Id"],
        ["--manage", MANAGE, "--operator", OPERATOR, "--frontend-url", f"{APP}/path"],
    ],
)
def test_AC_INT_01_invalid_arguments_exit_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        e2e_integrations.main(argv)

    assert raised.value.code == 2
