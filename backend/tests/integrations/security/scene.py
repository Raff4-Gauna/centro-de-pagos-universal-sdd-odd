"""An organization, its owner and two credential sets: what each path of the suite starts from."""

from __future__ import annotations

import uuid
from typing import Any

from django.test import Client

from apps.common.authz.roles import Role
from apps.common.tenancy.current import tenant_scope
from apps.identity.models import User
from apps.integrations.engine import IntegrationContext, Operation
from apps.integrations.providers.fake.adapter import account_of
from apps.integrations.providers.fake.world import world
from apps.integrations.services.resolve_context import resolve_integration_context
from apps.tenancy.models import Organization
from tests.integrations.api.test_webhook_key_regenerate import member
from tests.integrations.security.leaks import Watch, assert_clean, new_set
from tests.integrations.services.test_manual_connection_test import connected
from tests.integrations.services.test_resolve_context import task_ctx
from tests.integrations.test_branch_link_constraints import new_branch
from tests.tenancy.api.probe import as_member, new_org

CONNECTION = Operation.TEST_CONNECTION


class Scene:
    """An organization and its owner, calling the API under ``watch``."""

    def __init__(self, client: Client, watch: Watch) -> None:
        client.raise_request_exception = False  # an unexpected error is the 500 a client gets
        self.client, self.watch = client, watch
        self.organization: Organization = new_org("A")
        self.owner: User = member(self.organization, Role.OWNER)
        self.old, self.new = new_set(), new_set()
        self.integration_id = ""

    def call(
        self, method: str, path: str = "", body: Any = None, *, root: str = "/api/integrations/"
    ) -> Any:
        content = {} if body is None else {"data": body, "content_type": "application/json"}
        headers = as_member(self.owner, self.organization.id)
        send = getattr(self.client, method)
        return self.watch.answer(send(f"{root}{path}", headers=headers, **content))

    def on(self, action: str, body: Any = None, method: str = "post") -> Any:
        return self.call(method, f"{self.integration_id}/{action}", body)

    def create(self, **changes: Any) -> Any:
        body = {"provider_code": "fake", "name": "Cuenta 1", "environment": "test"}
        return self.call("post", "", {**body, **changes})

    def created(self) -> None:
        response = self.create(credentials=self.old)
        assert response.status_code == 201
        self.integration_id = response.json()["id"]

    def disconnected(self) -> None:
        self.created()
        assert self.on("disconnect/", {}).status_code == 200

    def same_account(self) -> None:
        world.script(CONNECTION, connected(account_of(self.old["api_token"])))

    def link(self, **changes: Any) -> Any:
        """``POST /api/branch-links/`` of a new branch, by default creating its Store."""
        branch = new_branch(self.organization, f"Sucursal {uuid.uuid4().hex[:8]}")
        ids = {"branch_id": str(branch.pk), "integration_id": self.integration_id}
        body = {**ids, "store_mode": "create", "data": {"location": "Centro"}, **changes}
        return self.call("post", "", body, root="/api/branch-links/")

    def stores(self) -> Any:
        return self.on("provider-stores/", method="get")

    def linked(self) -> dict[str, Any]:
        """The integration with a new link whose Store exists at the provider; the link."""
        self.created()
        response = self.link()
        assert response.status_code == 201
        return dict(response.json())

    def register(self, link: dict[str, Any], **changes: Any) -> Any:
        """``POST /api/cash-registers/`` over ``link``, by default creating its POS."""
        ids = {name: link[name] for name in ("branch_id", "integration_id")}
        body = {**ids, "name": "Caja 1", "mode": "create", **changes}
        return self.call("post", "", body, root="/api/cash-registers/")

    def pos(self, link: dict[str, Any]) -> Any:
        return self.call("get", f"{link['id']}/provider-pos/", root="/api/branch-links/")

    def resolve(self) -> IntegrationContext:
        ctx = task_ctx(self.organization)
        with tenant_scope(ctx):
            return resolve_integration_context(ctx, uuid.UUID(self.integration_id))

    def read(self) -> None:
        assert self.call("get").status_code == 200
        assert self.call("get", f"{self.integration_id}/").status_code == 200

    def assert_no_leak(self) -> None:
        assert_clean(self.watch.places(), *self.old.values(), *self.new.values())
