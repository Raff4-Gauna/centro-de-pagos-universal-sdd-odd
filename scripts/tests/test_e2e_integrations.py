"""AC-INT-01/33/35 (T-INT-52): the steps of ``scripts/e2e_integrations.py``, against a fake stack.

``IntegrationsStack`` adds the integrations API of SPEC-04, with a ``FakeAdapter`` of a few dicts,
to the ``FakeStack`` of the tenancy E2E (BFF, Django, the fake OIDC provider and ``manage.py``).
Healthy by default; each test breaks one behaviour and expects the step that fails, without the
token of the run nor a link, a cookie or an email in the output.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any

import e2e_integrations
import e2e_login
import e2e_tenancy
import pytest
from e2e_login import Response
from test_e2e_tenancy import APP, LEAK_MARK, MANAGE, OPERATOR, RUN, FakeStack, page, reply

INTEGRATIONS = "/api/integrations/"
NOT_ALLOWED = reply(405, {"code": "method_not_allowed"})


def user_id(email: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, email))


@dataclass
class IntegrationsStack(FakeStack):
    """One integration at most, as the script creates; a flag breaks one behaviour."""

    fake_enabled: bool = True
    test_result: str = "connected"
    echo_token: bool = False
    creator_is_other: bool = False
    pos_unlisted: bool = False
    import_accepted: bool = False
    disconnect_keeps_set: bool = False
    disconnect_drops_registers: bool = False
    delete_allowed: bool = False
    reactivate_without_set: bool = False
    token: str | None = None
    integration: dict[str, Any] = field(default_factory=dict)
    links: list[dict[str, Any]] = field(default_factory=list)
    registers: list[dict[str, Any]] = field(default_factory=list)
    pos: list[str] = field(default_factory=list)
    adapter_calls: list[str] = field(default_factory=list)

    def api(self, method: str, path: str, email: str, org: str | None, data: object) -> Response:
        if (method, path) == ("GET", "/api/me/"):
            return reply(200, {"id": user_id(email), "email": email})
        if path.startswith(("/api/integration", "/api/branch-links/", "/api/cash-registers/")):
            assert org is not None
            assert self.orgs[org][email] in {"owner", "admin"}
            assert data is None or isinstance(data, dict)
            return self.integrations_api(method, path, email, data or {})
        return super().api(method, path, email, org, data)

    def integrations_api(
        self, method: str, path: str, email: str, data: dict[str, Any]
    ) -> Response:
        route, item = (method, path), self.integration
        if route == ("GET", "/api/integration-providers/"):
            entry = {"provider_code": "fake", "capabilities": ["pos_management", "qr_payment"]}
            return reply(200, [entry] if self.fake_enabled else [])
        if route == ("POST", INTEGRATIONS):
            return self.create(email, data)
        if route == ("GET", INTEGRATIONS):
            return page([item])
        if path == f"{INTEGRATIONS}{item['id']}/":
            if method == "DELETE":
                return reply(204, {}) if self.delete_allowed else NOT_ALLOWED
            return reply(200, item)
        if path.endswith("/test-connection/"):
            self.adapter_calls.append("test_connection")
            account = item["management"]["account_id"]
            return reply(200, {"connection_status": "connected", "account_id": account})
        if path.endswith("/disconnect/"):
            return self.disconnect()
        if path.endswith("/reactivate/"):
            return self.reactivate(data)
        if path.endswith("/provider-pos/"):
            self.adapter_calls.append("list_pos")
            return reply(
                200, [] if self.pos_unlisted else [{"ref": p, "name": "x"} for p in self.pos]
            )
        if route == ("POST", "/api/branch-links/"):
            assert data["store_mode"] == "create"
            assert data["data"]["location"]
            self.adapter_calls.append("ensure_store")
            link = {"id": str(uuid.uuid4()), "branch_id": data["branch_id"], "is_active": True}
            link |= {"integration_id": data["integration_id"], "store_origin": "created"}
            self.links.append(link | {"store_ref": f"fake-store-{uuid.uuid4().hex}"})
            return reply(201, self.links[-1])
        if route == ("GET", "/api/branch-links/"):
            return page(self.links)
        if route == ("POST", "/api/cash-registers/"):
            return self.add_register(data)
        if route == ("GET", "/api/cash-registers/"):
            return page(self.registers)
        raise AssertionError(f"unexpected {method} {path}")

    def create(self, email: str, data: dict[str, Any]) -> Response:
        assert data["provider_code"] == "fake"
        assert data["environment"] == "test"
        self.token = data["credentials"]["api_token"]
        self.adapter_calls.append("test_connection")
        creator = user_id("someone@else.test" if self.creator_is_other else email)
        secrets_ = [{"name": "api_token", "configured": True}]
        public = {"api_token": self.token} if self.echo_token else {}
        management: dict[str, Any] = {"account_id": "fake-acct-1", "created_by_id": creator}
        management["credentials"] = {"public_fields": public, "secret_fields": secrets_}
        self.integration = {
            "id": str(uuid.uuid4()),
            "provider_code": "fake",
            "status": "active",
            "connection_status": self.test_result,
            "management": management,
        }
        test = {"result": self.test_result, "reason": None}
        return reply(201, self.integration | {"connection_test": test})

    def add_register(self, data: dict[str, Any]) -> Response:
        if data["mode"] == "create":
            self.adapter_calls.append("ensure_pos")
            self.pos.append(f"fake-pos-{uuid.uuid4().hex}")
            ref, origin = self.pos[-1], "created"
        else:
            ref, origin = data["provider_ref"], "imported"
            if any(r["provider_ref"] == ref for r in self.registers) and not self.import_accepted:
                return reply(409, {"code": "conflict"})
        register: dict[str, Any] = {"id": str(uuid.uuid4()), "provider_ref": ref, "origin": origin}
        register |= {"integration_id": data["integration_id"], "is_active": True}
        self.registers.append(register)
        return reply(201, register)

    def disconnect(self) -> Response:
        item = self.integration
        item["status"], item["connection_status"] = "disconnected", "unverified"
        if not self.disconnect_keeps_set:
            item["management"]["credentials"] = None
        if self.disconnect_drops_registers:
            self.registers[0]["is_active"] = False
        return reply(200, item)

    def reactivate(self, data: dict[str, Any]) -> Response:
        item = self.integration
        if "credentials" not in data and not self.reactivate_without_set:
            return reply(400, {"code": "validation_error", "errors": {"credentials": ["x"]}})
        if "credentials" in data:
            assert data["credentials"] == {"api_token": self.token}
            self.adapter_calls.append("test_connection")
        item["status"], item["connection_status"] = "active", "connected"
        return reply(200, item | {"connection_test": {"result": "connected", "reason": None}})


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
