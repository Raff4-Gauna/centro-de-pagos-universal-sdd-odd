"""A fake stack with the integrations API of SPEC-04, for the tests of ``e2e_integrations.py``.

``IntegrationsStack`` adds that API, with a ``FakeAdapter`` of a few dicts, to the ``FakeStack`` of
the tenancy E2E (BFF, Django, the fake OIDC provider and ``manage.py``). Healthy by default.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field, replace
from typing import Any

from e2e_login import Response
from test_e2e_tenancy import FakeStack, page, reply

INTEGRATIONS = "/api/integrations/"
ACCOUNT = "fake-acct-1"
NOT_ALLOWED = reply(405, {"code": "method_not_allowed"})


def user_id(email: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, email))


def merged(body: Any, changes: dict[str, Any]) -> Any:
    """``body`` with ``changes``, also inside its objects; in a list, in each of its rows."""
    if isinstance(body, list):
        return [merged(row, changes) for row in body]
    inner = {
        key: merged(body.get(key, {}), value) if isinstance(value, dict) else value
        for key, value in changes.items()
    }
    return {**body, **inner}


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
    token_in_header: bool = False
    unlisted: bool = False
    tested_account: str = ACCOUNT
    refused_import_saves: bool = False
    disconnected_as: dict[str, str] = field(
        default_factory=lambda: {"status": "disconnected", "connection_status": "unverified"}
    )
    disconnected_account: str = ACCOUNT
    disconnect_drops_links: bool = False
    refused_reactivation_activates: bool = False
    reactivated_account: str = ACCOUNT
    # (method, end of the path) -> the fields changed in that answer, or its whole body as text,
    # without changing the stack.
    tampered: dict[tuple[str, str], dict[str, Any] | str] = field(default_factory=dict)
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
            answer = self.integrations_api(method, path, email, data or {})
            for (verb, ending), changes in self.tampered.items():
                if method == verb and path.endswith(ending):
                    if not isinstance(changes, str):
                        changes = json.dumps(merged(json.loads(answer.body), changes))
                    answer = replace(answer, body=changes)
            return answer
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
            return page([] if self.unlisted else [item])
        if path == f"{INTEGRATIONS}{item['id']}/":
            if method == "DELETE":
                return reply(204, {}) if self.delete_allowed else NOT_ALLOWED
            return reply(200, item)
        if path.endswith("/test-connection/"):
            self.adapter_calls.append("test_connection")
            result = {"connection_status": "connected", "account_id": self.tested_account}
            return reply(200, result)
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
        management: dict[str, Any] = {"account_id": ACCOUNT, "created_by_id": creator}
        management["credentials"] = {"public_fields": public, "secret_fields": secrets_}
        self.integration = {
            "id": str(uuid.uuid4()),
            "provider_code": "fake",
            "status": "active",
            "connection_status": self.test_result,
            "management": management,
        }
        test = {"result": self.test_result, "reason": None}
        created = reply(201, self.integration | {"connection_test": test})
        if self.token_in_header:
            return replace(created, headers=(*created.headers, ("X-Debug", f"t={self.token}")))
        return created

    def add_register(self, data: dict[str, Any]) -> Response:
        if data["mode"] == "create":
            self.adapter_calls.append("ensure_pos")
            self.pos.append(f"fake-pos-{uuid.uuid4().hex}")
            ref, origin = self.pos[-1], "created"
        else:
            ref, origin = data["provider_ref"], "imported"
        taken = any(r["provider_ref"] == ref for r in self.registers) and not self.import_accepted
        if taken and not self.refused_import_saves:
            return reply(409, {"code": "conflict"})
        register: dict[str, Any] = {"id": str(uuid.uuid4()), "provider_ref": ref, "origin": origin}
        register |= {"integration_id": data["integration_id"], "is_active": True}
        self.registers.append(register)
        return reply(409, {"code": "conflict"}) if taken else reply(201, register)

    def disconnect(self) -> Response:
        item = self.integration
        item.update(self.disconnected_as)
        item["management"]["account_id"] = self.disconnected_account
        if not self.disconnect_keeps_set:
            item["management"]["credentials"] = None
        if self.disconnect_drops_registers:
            self.registers[0]["is_active"] = False
        if self.disconnect_drops_links:
            self.links[0]["is_active"] = False
        return reply(200, item)

    def reactivate(self, data: dict[str, Any]) -> Response:
        item = self.integration
        if "credentials" not in data and not self.reactivate_without_set:
            if self.refused_reactivation_activates:
                item["status"] = "active"
            return reply(400, {"code": "validation_error", "errors": {"credentials": ["x"]}})
        if "credentials" in data:
            assert data["credentials"] == {"api_token": self.token}
            self.adapter_calls.append("test_connection")
        item["status"], item["connection_status"] = "active", "connected"
        item["management"]["account_id"] = self.reactivated_account
        return reply(200, item | {"connection_test": {"result": "connected", "reason": None}})
